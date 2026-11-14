"""纯 numpy RUL 网络（``phm.models.nn_numpy``）的正确性验证.

运行::

    cd phm-system/algo && python -m unittest tests.test_nn -v

测试清单（对应任务要求 1-6）
--------------------------
1. :class:`TestNumericGradient`  —— **中心差分梯度校验（最重要）**：
   对 ``Dense`` / ``Conv1d`` / ``LSTM`` / 完整 ``CNNLSTM``（含两个消融变体）的
   **每一个参数张量**做数值梯度校验，相对误差 < 1e-5（float64，eps=1e-6）。
   相对误差定义（与数值分析惯例一致，分母加下限防 0 除）::

       rel = |g_ana - g_num| / max(|g_ana| + |g_num|, 1e-8)

2. :class:`TestAdam`              —— 二次函数 ``f(w)=(w-3)^2`` 用 Adam 迭代 200 步，``|w-3| < 1e-3``。
3. :class:`TestEndToEnd`          —— 已知解析解的合成 RUL 任务：
   ``x_f(t) = a_f (t/T)^1.3 + 噪声``、``RUL = T - t``（``RUL_CLIP=125`` 截断）；
   30 epoch 后 ``rmse_model < 0.8 * rmse_baseline``（基线=预测训练集均值），并打印两者。
4. :class:`TestQuantileHead`      —— 分位数头：``lower <= median <= upper`` 对**所有样本**成立；
   ``pinball_loss`` 在预测值 = 真值时取最小（直接计算验证）。
5. :class:`TestOverfit`           —— 8 个样本、300 步，训练损失降到初始值的 5% 以下。
6. :class:`TestSaveLoad`          —— ``save`` / ``load`` 后前向输出逐元素一致（rtol=1e-10）。

数值稳定性说明（实测发现，详见各类 docstring）
--------------------------------------------
- LSTM 的 sigmoid/tanh 在前激活较大时会 ``exp`` 溢出 -> 本实现用分段公式消除；
- 梯度爆炸：``Adam`` 与 ``fit`` 做**全局 L2 范数裁剪**，测试中打印 ``max|g|`` 观察；
- ReLU 在 ``x == 0`` 处不可导，数值校验必须保证前激活**严格非零**（见
  :func:`_assert_no_relu_kink`），否则中心差分给出 1/2 斜率而解析梯度给 0。
"""
from __future__ import annotations

import math
import shutil
import unittest
from pathlib import Path

import numpy as np

from phm.config import RUL_CLIP
from phm.metrics import mpiw, picp, rmse
from phm.models.nn_numpy import (Adam, CNNLSTM, CNNOnly, Conv1d, Dense, Dropout,
                                 GlobalAvgPool1d, LSTM, LSTMOnly, ReLU, col2im,
                                 evaluate, fit, im2col, monotonicity_penalty,
                                 monotonicity_penalty_backward, mse_loss,
                                 mse_loss_backward, pinball_loss,
                                 pinball_loss_backward, predict, sigmoid,
                                 softplus, tanh)

# 相对误差容限（任务要求 < 1e-5）
TOL = 1e-5
EPS = 1e-6

#: 保存/加载测试用的临时目录。**刻意放在工作区**而不是系统 TEMP：
#: 本会话的文件沙箱只允许写工作区（``AppData\Local\Temp`` 会被拒绝），
#: 用 ``tempfile`` 会得到 ``PermissionError``。
WORKDIR_TMP = Path(__file__).resolve().parent / "_tmp_nn_saveload"


# ===========================================================================
# 公共工具
# ===========================================================================
def _to_float64(*arrs):
    """把数组强制转成 float64（本实现全程 float64，PyTorch 的 Conv/LSTM 只支持 float32）."""
    return tuple(np.asarray(a, dtype=np.float64) for a in arrs)


def _rel_err(a: np.ndarray, b: np.ndarray) -> float:
    """全局相对误差 ``max|a-b| / max(|a|+|b|, 1e-8)``（逐元素后取最大）."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    denom = np.maximum(np.abs(a) + np.abs(b), 1e-8)
    return float(np.max(np.abs(a - b) / denom))


def _grad_check(test: unittest.TestCase, model, x, dy_fn, tag: str,
                eps: float = EPS, tol: float = TOL, verbose: bool = True):
    """对 ``model`` 的**每一个参数张量**做中心差分数值梯度校验.

    参数
    ----
    - ``model``: 需实现 ``forward(x, training)`` / ``backward(dy)`` / ``params()``
    - ``x``: 固定输入（float64）
    - ``dy_fn(y) -> dy``: 把前向输出映射成"损失对输出的梯度"。
      本测试用一个**固定的线性标量函数** ``L = sum(dy * y)`` 来定义损失，
      于是 ``dL/dy = dy``，与 ``model.backward`` 的接口完全一致。
      校验的是雅可比-向量积 ``(dL/dtheta)_ana`` vs ``(dL/dtheta)_num``：
      由于 ``dy`` 固定，所有参数张量都被激活，无需多次随机投影。
    - 中心差分（二阶精度）::

          g_num[i] = (L(theta + eps*e_i) - L(theta - eps*e_i)) / (2*eps)

    返回 ``(最大相对误差, {参数名: 相对误差})``。
    """
    x, = _to_float64(x)
    y = np.asarray(model.forward(x, training=False), dtype=np.float64)
    dy = np.asarray(dy_fn(y), dtype=np.float64)
    model.backward(dy)                                   # 累积解析梯度

    errs = {}
    for name, arr in model.params():
        grad = None
        for gname, garr in model.named_grads():
            if gname == name:
                grad = np.array(garr, dtype=np.float64, copy=True)
                break
        test.assertIsNotNone(grad, f"{tag}: 找不到参数 {name} 的解析梯度")
        test.assertEqual(grad.shape, arr.shape, f"{tag}: {name} 梯度形状不一致")
        d_num = np.zeros_like(arr, dtype=np.float64)
        base = arr.copy()                                  # 原值备份（用于还原）
        flat = arr.reshape(-1)                             # **原地**视图：扰动真的改到参数
        for i in range(flat.size):
            orig = flat[i]
            flat[i] = orig + eps
            yp = float(np.sum(dy * np.asarray(model.forward(x, training=False), dtype=np.float64)))
            flat[i] = orig - eps
            ym = float(np.sum(dy * np.asarray(model.forward(x, training=False), dtype=np.float64)))
            flat[i] = orig
            d_num.reshape(-1)[i] = (yp - ym) / (2.0 * eps)
        arr[...] = base                                    # 还原（double check 无副作用）
        err = _rel_err(grad, d_num)
        errs[name] = err
        if verbose:
            print(f"    [grad] {tag:22s} {name:14s} shape={str(arr.shape):14s} "
                  f"rel_err={err:.3e}")
        test.assertLess(err, tol, f"{tag}: 参数 {name} 数值梯度相对误差 {err:.3e} >= {tol:g}")
    test.assertTrue(errs, f"{tag}: 模型没有任何参数")
    return max(errs.values()), errs


def _assert_no_relu_kink(test: unittest.TestCase, layer, x, tag: str):
    """断言 ReLU 前的卷积输出**严格非零**（避免不可导点让数值校验失效）."""
    pre = layer.forward(x, training=False)
    test.assertTrue(np.all(pre != 0.0),
                    f"{tag}: 存在恰好为 0 的前激活（ReLU 不可导点），请换随机种子")
    return pre


def make_synthetic_rul(n: int, T: int = 30, F: int = 4, t_max: int = 200,
                       noise: float = 0.02, seed: int = 0, clip: float = RUL_CLIP):
    """构造**已知解析解**的合成 RUL 任务（任务要求 3）.

    物理模型（每个通道 f 一个幅值 ``a_f``，共同的幂律退化指数 1.3）::

        a_f ~ U(0.5, 2.0)                      每台设备一个随机幅值（设备间差异）
        t   = t0, t0+1, ..., t0+T-1            一个长度为 T 的连续窗口
        x_f(t) = a_f * (t / t_max)^1.3 + eps_f(t),   eps_f ~ N(0, noise^2)
        RUL   = clip(t_max - t, 0, clip)       标签（``RUL_CLIP = 125`` 分段截断）

    - ``t0 ~ U(0, t_max - T)``：窗口起始时刻随机 -> 样本覆盖整个寿命区间；
    - 前 ``F-1`` 个通道是这种退化量（互相同相、幅值不同），
      第 ``F`` 个通道是**纯噪声**（不携带信息，用于检验模型不会瞎学噪声）；
    - 输入按训练集的均值/标准差做 z-score（notes-B §1.1b：**仅在训练集上拟合**）。

    返回 ``(X, y, t0_arr)``，``X`` 形状 ``(n, T, F)``、``y`` 形状 ``(n,)``。
    """
    rng = np.random.default_rng(seed)
    X = np.zeros((n, T, F))
    y = np.zeros(n)
    t0s = rng.integers(0, t_max - T + 1, size=n)
    for i in range(n):
        a = rng.uniform(0.5, 2.0, size=F - 1)
        t = np.arange(t0s[i], t0s[i] + T, dtype=float)
        for f in range(F - 1):
            X[i, :, f] = a[f] * (t / t_max) ** 1.3 + rng.normal(0.0, noise, size=T)
        X[i, :, F - 1] = rng.normal(0.0, 1.0, size=T)      # 纯噪声通道（无信息）
        y[i] = float(np.clip(t_max - t[-1], 0.0, clip))
    return X, y, t0s.astype(float)


def standardize(Xtr, Xva):
    """按**训练集**统计量做 z-score（notes-B §1.1b：scaler 只在训练集上拟合）.

    ``std`` 加下限 1e-8 防零方差通道（例如本项目 demo 中的常值传感器）。
    """
    mu = Xtr.reshape(-1, Xtr.shape[-1]).mean(axis=0)
    sd = Xtr.reshape(-1, Xtr.shape[-1]).std(axis=0)
    sd = np.where(sd < 1e-8, 1.0, sd)
    return (Xtr - mu) / sd, (Xva - mu) / sd, mu, sd


# ===========================================================================
# 1. 数值梯度校验
# ===========================================================================
class TestNumericGradient(unittest.TestCase):
    """逐参数中心差分梯度校验（最重要的一组）.

    ``dy`` 统一取常数（全 1 或固定权重），此时被校验的是"损失对参数"的
    雅可比-向量积：因为 ``dy`` 与参数无关，解析梯度 ``backward(dy)`` 与
    数值差分的目标完全一致，不会引入投影误差。

    ReLU 不可导点：前激活恰好为 0 时中心差分给 1/2 斜率、解析梯度给 0，
    会让相对误差变成 0.5。故各类在构造输入时用固定种子并**断言无 0 前激活**。
    """

    def test_dense_all_params(self):
        """``Dense``: ``y = xW + b``，校验 W 与 b 两个张量."""
        rng = np.random.default_rng(11)
        x = rng.normal(size=(5, 7))
        m = Dense(7, 3, rng, "fc")
        err, errs = _grad_check(self, m, x, lambda y: np.ones_like(y), "Dense(7->3)")
        self.assertLess(err, TOL)
        # 解析对照：dL/db 必须等于 batch 求和（5 个样本各贡献 1）-> 全为 5.0
        np.testing.assert_allclose(m.db, np.full(3, 5.0), rtol=1e-12)

    def test_conv1d_all_params(self):
        """``Conv1d``: VALID 卷积 ``(B,C_in,T)->(B,C_out,T-k+1)``，校验 W 与 b."""
        rng = np.random.default_rng(12)
        x = rng.normal(size=(3, 4, 9))
        m = Conv1d(4, 5, k=3, rng=rng, name="conv")
        # 先做一次前向，确认无 ReLU 前激活为 0（这里没有 ReLU，但仍检查数值范围）
        m.forward(x)
        self.assertEqual(m.forward(x).shape, (3, 5, 7), "VALID 卷积输出长度应为 T-k+1")
        err, _ = _grad_check(self, m, x, lambda y: np.ones_like(y), "Conv1d(4->5,k=3)")
        self.assertLess(err, TOL)

    def test_conv1d_kernel1_and_kernel5(self):
        """k=1（逐点卷积）与 k=5 也要正确，验证 im2col/col2im 对任意核长成立."""
        rng = np.random.default_rng(13)
        for k in (1, 5):
            x = rng.normal(size=(2, 3, 8))
            m = Conv1d(3, 4, k=k, rng=rng, name=f"conv{k}")
            err, _ = _grad_check(self, m, x, lambda y: np.ones_like(y),
                                 f"Conv1d(3->4,k={k})", verbose=False)
            self.assertLess(err, TOL, f"k={k} 的卷积梯度校验失败")

    def test_im2col_col2im_adjoint(self):
        """``col2im`` 必须是 ``im2col`` 的**伴随算子**：``<im2col(x), G> = <x, col2im(G)>``.

        这是卷积反向传播正确性的线性代数根据（重叠位置必须累加）。
        """
        rng = np.random.default_rng(14)
        x = rng.normal(size=(2, 3, 10))
        g = rng.normal(size=(2, 3 * 4, 7))
        lhs = float(np.sum(im2col(x, 4) * g))
        rhs = float(np.sum(x * col2im(g, 4, 10)))
        self.assertAlmostEqual(lhs, rhs, places=10, msg="col2im 不是 im2col 的伴随")

    def test_lstm_all_params(self):
        """``LSTM`` 校验 ``Wx/Wh/b`` 三个张量（门序 [i,f,o,g]）."""
        rng = np.random.default_rng(15)
        x = rng.normal(size=(3, 6, 4))
        m = LSTM(4, 5, rng, "lstm")
        h = m.forward(x)
        self.assertEqual(h.shape, (3, 5), "默认应返回末步 h_T")
        seq = m.forward(x, return_sequence=True)
        self.assertEqual(seq.shape, (3, 6, 5), "return_sequence=True 应返回全序列")
        np.testing.assert_allclose(seq[:, -1, :], h, rtol=1e-12)
        err, _ = _grad_check(self, m, x, lambda y: np.ones_like(y), "LSTM(D=4,H=5)")
        self.assertLess(err, TOL)

    def test_lstm_return_sequence_backward(self):
        """``return_sequence=True`` 时反向也必须正确（全序列都有输出梯度）."""
        rng = np.random.default_rng(16)
        x = rng.normal(size=(2, 5, 3))
        m = LSTM(3, 4, rng, "lstm")
        y = m.forward(x, return_sequence=True)
        dy = rng.normal(size=y.shape)
        m.backward(dy, return_sequence=True)
        for name, arr in m.params():
            grad = dict(m.grads())[name].copy()
            dnum = np.zeros_like(arr)
            base = arr.copy()
            flat = arr.reshape(-1)                         # **原地**视图
            for i in range(flat.size):
                o = flat[i]
                flat[i] = o + EPS
                lp = float(np.sum(dy * m.forward(x, return_sequence=True)))
                flat[i] = o - EPS
                lm = float(np.sum(dy * m.forward(x, return_sequence=True)))
                flat[i] = o
                dnum.reshape(-1)[i] = (lp - lm) / (2 * EPS)
            arr[...] = base
            err = _rel_err(grad, dnum)
            self.assertLess(err, TOL, f"{name} 全序列反向梯度错误 (rel={err:.2e})")

    def test_relu_and_pool_layers(self):
        """``ReLU`` / ``GlobalAvgPool1d`` 的链式反向（用有限差分损失间接校验）."""
        rng = np.random.default_rng(17)
        x = rng.normal(size=(4, 3, 6))
        relu = ReLU()
        y = relu.forward(x)
        dy = rng.normal(size=y.shape)
        np.testing.assert_allclose(relu.backward(dy), dy * (x > 0), rtol=1e-14)
        pool = GlobalAvgPool1d()
        p = pool.forward(x)
        self.assertEqual(p.shape, (4, 3))
        g = rng.normal(size=p.shape)
        np.testing.assert_allclose(pool.backward(g), np.repeat(g[:, :, None], 6, 2) / 6.0,
                                   rtol=1e-14)

    def test_dropout_forward_backward_and_inference(self):
        """``Dropout``：训练时 inverted（期望不变），推理时恒等."""
        rng = np.random.default_rng(18)
        x = np.ones((400, 50))
        d = Dropout(0.3, seed=3)
        y = d.forward(x, training=True)
        # inverted dropout 的期望保持 E[y]=x=1
        self.assertLess(abs(float(y.mean()) - 1.0), 0.02, "inverted dropout 期望应保持不变")
        self.assertTrue(np.all((y == 0.0) | np.isclose(y, 1.0 / 0.7)), "缩放应为 1/(1-p)")
        mask = (y != 0.0)
        np.testing.assert_allclose(d.backward(np.ones_like(y))[mask], 1.0 / 0.7, rtol=1e-12)
        # 推理：恒等，且不消耗随机数
        y_inf = d.forward(x, training=False)
        np.testing.assert_array_equal(y_inf, x)
        np.testing.assert_array_equal(d.backward(x), x)

    def test_full_cnnlstm_all_params(self):
        """**完整 CNNLSTM** 的每一个参数张量做数值梯度校验（回归头，dropout=0）."""
        rng = np.random.default_rng(19)
        x = rng.normal(size=(2, 8, 3))
        m = CNNLSTM(in_ch=3, T=8, conv_ch=(4, 5), lstm_hidden=4, hidden=6,
                    head="regression", dropout=0.0, seed=7)
        # 断言 ReLU 前激活严格非零（否则数值梯度在不可导点失效）
        xc = np.ascontiguousarray(np.transpose(x, (0, 2, 1)))
        _assert_no_relu_kink(self, m.conv1, xc, "CNNLSTM.conv1")
        p1 = m.relu1.forward(m.conv1.forward(xc))
        _assert_no_relu_kink(self, m.conv2, p1, "CNNLSTM.conv2")
        y = m.forward(x)
        self.assertEqual(y.shape, (2, 1), "回归头应输出 (B,1)")
        n_par = sum(a.size for _n, a in m.params())
        print(f"    [grad] 完整 CNNLSTM 参数量 = {n_par}（共 {len(m.params())} 个张量）")
        err, errs = _grad_check(self, m, x, lambda yy: np.ones_like(yy), "CNNLSTM")
        self.assertLess(err, TOL)
        self.assertGreaterEqual(len(errs), 10, "CNNLSTM 参数张量数偏少，可能漏层")

    def test_cnnlstm_quantile_head_all_params(self):
        """分位数头（3 输出）的梯度同样正确（``dy`` 取非均匀固定权重以激活三列）."""
        rng = np.random.default_rng(20)
        x = rng.normal(size=(2, 8, 3))
        m = CNNLSTM(in_ch=3, T=8, conv_ch=(4, 5), lstm_hidden=4, hidden=6,
                    head="quantile", dropout=0.0, seed=8)
        w = np.array([[0.7, -1.3, 2.1]])
        err, _ = _grad_check(self, m, x, lambda y: np.ones_like(y) * w, "CNNLSTM-quantile",
                             tol=TOL)
        self.assertLess(err, TOL)

    def test_ablation_models_all_params(self):
        """消融变体 ``CNNOnly`` / ``LSTMOnly`` 的每一个参数张量也要通过校验."""
        rng = np.random.default_rng(21)
        x = rng.normal(size=(2, 8, 3))
        mc = CNNOnly(in_ch=3, T=8, conv_ch=(4, 5), hidden=6, dropout=0.0, seed=9)
        xc = np.ascontiguousarray(np.transpose(x, (0, 2, 1)))
        _assert_no_relu_kink(self, mc.conv1, xc, "CNNOnly.conv1")
        err_c, _ = _grad_check(self, mc, x, lambda y: np.ones_like(y), "CNNOnly", verbose=False)
        self.assertLess(err_c, TOL)
        ml = LSTMOnly(in_ch=3, T=8, hidden=4, fc_hidden=6, dropout=0.0, seed=10)
        err_l, _ = _grad_check(self, ml, x, lambda y: np.ones_like(y), "LSTMOnly", verbose=False)
        self.assertLess(err_l, TOL)

    def test_backward_input_gradient_is_checked_indirectly(self):
        """``backward`` 返回的 ``dx`` 也要对：用"输入也当参数"的差分法校验.

        做法：把 ``x`` 当成自由变量，比较 ``model.backward(dy)``（返回 dL/dx）
        与对 ``x`` 做中心差分的结果。
        """
        rng = np.random.default_rng(22)
        x = rng.normal(size=(2, 8, 3))
        m = CNNLSTM(in_ch=3, T=8, conv_ch=(4, 5), lstm_hidden=4, hidden=6,
                    dropout=0.0, seed=11)
        dy = np.ones((2, 1))
        self.assertEqual(m.forward(x).shape, (2, 1))
        dx_ana = m.backward(dy)                      # 损失对输入的梯度 (B,T,F)
        dx_num = np.zeros_like(x)
        for i in range(x.shape[0]):
            for j in range(x.shape[1]):
                for f in range(x.shape[2]):
                    o = x[i, j, f]
                    x[i, j, f] = o + EPS
                    lp = float(np.sum(dy * m.forward(x)))
                    x[i, j, f] = o - EPS
                    lm = float(np.sum(dy * m.forward(x)))
                    x[i, j, f] = o
                    dx_num[i, j, f] = (lp - lm) / (2 * EPS)
        self.assertLess(_rel_err(dx_ana, dx_num), TOL,
                        "backward 返回的 dx 与数值梯度不符（链式回传有误）")


# ===========================================================================
# 2. Adam 单步下降
# ===========================================================================
class TestAdam(unittest.TestCase):
    def test_adam_converges_on_quadratic(self):
        """``f(w) = (w-3)^2``，Adam 迭代 200 步后 ``|w-3| < 1e-3``."""
        w = np.array([0.0])
        opt = Adam(lr=0.1, clip_value=1.0)
        hist = []
        for _ in range(200):
            g = 2.0 * (w - 3.0)                     # df/dw = 2(w-3)
            opt.step([w], [g])
            hist.append(abs(float(w[0]) - 3.0))
        print(f"    [adam] 200 步后 w = {float(w[0]):.10f}，|w-3| = {hist[-1]:.3e}，"
              f"初始 |w-3| = {hist[0]:.3e}")
        self.assertLess(hist[-1], 1e-3, f"Adam 未收敛: |w-3|={hist[-1]:.3e}")
        self.assertLess(hist[-1], hist[0], "损失必须下降")

    def test_adam_bias_correction_matches_manual_formula(self):
        """第一、二步与手写公式逐步对齐（验证偏差校正实现无误）."""
        w = np.array([1.0])
        opt = Adam(lr=0.05, beta1=0.9, beta2=0.999, eps=1e-8, clip_value=None)
        m = np.zeros(1)
        v = np.zeros(1)
        for t in range(1, 6):
            g = np.array([2.0 * (w[0] - 3.0)])
            opt.step([w], [g])
            m = 0.9 * m + 0.1 * g
            v = 0.999 * v + 0.001 * g * g
            w_exp = w  # 占位，实际在下方重算
        # 独立重放一遍解析公式
        w2 = np.array([1.0])
        m2 = np.zeros(1)
        v2 = np.zeros(1)
        for t in range(1, 6):
            g = np.array([2.0 * (w2[0] - 3.0)])
            m2 = 0.9 * m2 + 0.1 * g
            v2 = 0.999 * v2 + 0.001 * g * g
            w2 = w2 - 0.05 * (m2 / (1 - 0.9 ** t)) / (np.sqrt(v2 / (1 - 0.999 ** t)) + 1e-8)
        np.testing.assert_allclose(w, w2, rtol=1e-12, atol=1e-15)

    def test_gradient_clipping_limits_norm(self):
        """梯度裁剪：全局范数超限时被缩放到 clip_value."""
        w = np.zeros(3)
        g = np.array([30.0, 40.0, 0.0])            # 范数 50
        opt = Adam(lr=0.0, clip_value=5.0)          # lr=0 -> 只看裁剪后的梯度范数
        norm = opt.step([w], [g])
        self.assertAlmostEqual(norm, 50.0, places=10, msg="应返回裁剪前范数")
        self.assertLessEqual(float(np.linalg.norm(g)), 5.0 + 1e-12, "裁剪后范数应为 clip_value")


# ===========================================================================
# 3. 端到端学习能力（合成解析任务 vs 朴素基线）
# ===========================================================================
class TestEndToEnd(unittest.TestCase):
    """已知解析解的合成 RUL 任务：``x_f(t)=a_f (t/T)^1.3+噪声``、``RUL = T - t``.

    基线 = "永远预测训练集 RUL 均值"（不利用任何输入信息），这是 RUL 文献中
    最常用的 naive baseline 之一（notes-B §1.1b 的 Raw Ridge 表格也说明：
    只有显著优于这种基线，才能证明网络真的学到了退化信息）。
    """

    @classmethod
    def setUpClass(cls):
        cls.T = 30                                       # notes-B §1.1b：窗口 30
        cls.Xtr, cls.ytr, _ = make_synthetic_rul(240, T=cls.T, F=4, seed=1)
        cls.Xva, cls.yva, _ = make_synthetic_rul(80, T=cls.T, F=4, seed=2)
        cls.Xtr, cls.Xva, cls.mu, cls.sd = standardize(cls.Xtr, cls.Xva)

    def test_cnnlstm_beats_naive_mean_baseline(self):
        """30 epoch 后 ``rmse_model < 0.8 * rmse_baseline``（打印两者数值）."""
        model = CNNLSTM(in_ch=4, T=self.T, conv_ch=(32, 64), lstm_hidden=32,
                        hidden=64, head="regression", dropout=0.3, seed=42)
        hist = fit(model, self.Xtr, self.ytr, self.Xva, self.yva,
                   epochs=30, batch_size=32, lr=3e-3, clip_value=5.0, seed=0, verbose=True)
        yv_hat, = predict(model, self.Xva)
        rmse_model = rmse(self.yva, yv_hat)
        rmse_base = rmse(self.yva, np.full_like(self.yva, float(self.ytr.mean())))
        print(f"    [e2e] CNNLSTM val RMSE = {rmse_model:.4f}  |  "
              f"朴素基线(训练集均值) RMSE = {rmse_base:.4f}  |  "
              f"比值 = {rmse_model / rmse_base:.3f}")
        print(f"    [e2e] train/val loss 首轮 = {hist['train_loss'][0]:.4f} / "
              f"{hist['val_loss'][0]:.4f}；末轮 = {hist['train_loss'][-1]:.4f} / "
              f"{hist['val_loss'][-1]:.4f}")
        print(f"    [e2e] 参数量 = {hist['n_params']}，最佳 val RMSE = "
              f"{hist['best_val_rmse']:.4f} @ epoch {hist['best_epoch']}")
        self.assertFalse(np.any(np.isnan(yv_hat)), "预测出现 NaN")
        self.assertLess(rmse_model, 0.8 * rmse_base,
                        f"模型 RMSE {rmse_model:.4f} 未显著优于基线 {rmse_base:.4f}")
        # NASA Score 只作为**评估**指标（notes-B §0：训练用 MSE、Score 只评估）
        ev = evaluate(model, self.Xva, self.yva)
        print(f"    [e2e] 评估指标（MSE 训练 / Score 仅评估）: "
              f"RMSE={ev['rmse']:.3f} MAE={ev['mae']:.3f} NASA_Score={ev['score']:.1f} "
              f"bias={ev['bias']:+.3f}")
        # 训练历史必须单调下降（容许早期波动：用前后 1/3 均值比较）
        head = float(np.mean(hist["train_loss"][:10]))
        tail = float(np.mean(hist["train_loss"][-10:]))
        self.assertLess(tail, head, "训练损失未下降")

    def test_ablation_models_also_beat_baseline(self):
        """消融变体（纯 CNN / 纯 LSTM）在同样预算下也应优于朴素基线.

        这是 notes-B §1.1b "1D CNN 与 LSTM 都能显著优于原始 Ridge/均值基线"的
        可复现性检查；同时给出论文对比实验所需的 RMSE 数值。
        """
        rmse_base = rmse(self.yva, np.full_like(self.yva, float(self.ytr.mean())))
        got = {}
        for kind, cls in (("CNNOnly", CNNOnly), ("LSTMOnly", LSTMOnly)):
            model = cls(in_ch=4, T=self.T, dropout=0.3, seed=7)
            fit(model, self.Xtr, self.ytr, self.Xva, self.yva,
                epochs=30, batch_size=32, lr=3e-3, clip_value=5.0, seed=0, verbose=False)
            yv_hat, = predict(model, self.Xva)
            got[kind] = rmse(self.yva, yv_hat)
        print(f"    [ablation] baseline={rmse_base:.4f}  " +
              "  ".join(f"{k}={v:.4f}" for k, v in got.items()))
        for k, v in got.items():
            self.assertLess(v, 0.9 * rmse_base, f"{k} 未优于朴素基线: {v:.4f} vs {rmse_base:.4f}")

    def test_clipping_keeps_labels_in_range(self):
        """标签必须被 ``RUL_CLIP`` 截断在 [0, 125]（notes-B §1.1b：MAX_RUL=130 同思想）."""
        _, y, _ = make_synthetic_rul(500, T=30, F=4, seed=5)
        self.assertLessEqual(float(y.max()), RUL_CLIP + 1e-12)
        self.assertGreaterEqual(float(y.min()), 0.0)
        self.assertTrue(np.any(y >= RUL_CLIP - 1e-9), "应存在被截断到上限的样本")


# ===========================================================================
# 4. 分位数头 + pinball 损失
# ===========================================================================
class TestQuantileHead(unittest.TestCase):
    def test_pinball_loss_minimized_at_truth(self):
        """``pinball_loss`` 在 ``y_hat == y`` 处取最小（直接计算验证）.

        对每个 tau 与一组候选预测值直接计算 ``rho_tau(y - y_hat)``，
        验证最小点就是 ``y_hat = y``；同时验证次梯度公式
        ``d rho/du = tau - 1{u<0}``（把解析梯度与数值差分对齐）。
        """
        y = np.array([[3.0], [10.0]])                                 # (B,1)
        taus = (0.1, 0.5, 0.9)
        for tau in taus:
            cand = np.linspace(y.min() - 5, y.max() + 5, 401)[:, None]
            # 每个候选值对所有样本取平均，找最小处
            losses = [pinball_loss(y, np.full_like(y, c), [tau]) for c in cand.ravel()]
            best = cand.ravel()[int(np.argmin(losses))]
            # 真值集合 {3, 10} 均应为最小点（分段线性，最小点不唯一时取最近）
            self.assertLess(min(abs(best - 3.0), abs(best - 10.0)), 0.05,
                            f"tau={tau}: pinball 最小值出现在 {best}，而非真值处")
            for c in (y.min() - 5, y.min() - 1, y.max() + 1, y.max() + 5):
                self.assertGreater(pinball_loss(y, np.full_like(y, c), [tau]),
                                   pinball_loss(y, y.copy(), [tau]) - 1e-12,
                                   f"tau={tau}: y_hat={c} 的损失应不小于 y_hat=y 的损失")
        # 解析梯度 vs 中心差分
        yp = np.array([[2.0, 3.5, 4.0], [9.0, 11.0, 12.0]])
        g_ana = pinball_loss_backward(y, yp, taus)
        num = np.zeros_like(yp)
        for i in range(yp.shape[0]):
            for k in range(yp.shape[1]):
                o = yp[i, k]
                yp[i, k] = o + 1e-7
                lp = pinball_loss(y, yp, taus)
                yp[i, k] = o - 1e-7
                lm = pinball_loss(y, yp, taus)
                yp[i, k] = o
                num[i, k] = (lp - lm) / 2e-7
        self.assertLess(_rel_err(g_ana, num), 1e-6, "pinball 解析梯度与数值梯度不符")

    def test_quantile_outputs_never_cross(self):
        """随机数据上训若干步后，``lower <= median <= upper`` 对**所有样本**成立.

        ⚠️ 实测观察（不是断言）：本测试只用 60 epoch、纯随机特征，
        ``PICP`` 仅约 0.44（名义 80% 区间），远低于名义覆盖率 —— 这是
        **欠训练 + 无信息特征**下的正常现象，不是 bug；真实数据上要报告
        PICP/MPIW（notes-B §6.2(4)(5)）必须**训练充分后再测**，
        且不能只报 PICP 而不报 MPIW（否则"无穷宽区间"即可刷满分，见 notes-B §6.3 第 3 条）。
        故这里只断言**不交叉**与**损失下降**，覆盖率仅打印供参考。
        """
        rng = np.random.default_rng(31)
        Xtr = rng.normal(size=(64, 20, 4))
        # 让标签与第 0 通道的均值线性相关（保证有可学信号）
        ytr = 10.0 * Xtr[:, :, 0].mean(axis=1) + 50.0
        Xva = rng.normal(size=(32, 20, 4))
        yva = 10.0 * Xva[:, :, 0].mean(axis=1) + 50.0
        model = CNNLSTM(in_ch=4, T=20, conv_ch=(8, 8), lstm_hidden=8, hidden=16,
                        head="quantile", dropout=0.0, seed=3)
        hist = fit(model, Xtr, ytr, Xva, yva, epochs=60, batch_size=16,
                   lr=5e-3, clip_value=5.0, seed=0, verbose=False)
        median, lower, upper = predict(model, Xva)
        n_bad = int(np.sum(~((lower <= median) & (median <= upper))))
        print(f"    [quantile] 交叉样本数 = {n_bad}/{len(median)}；"
              f"pinball 损失 {hist['train_loss'][0]:.4f} -> {hist['train_loss'][-1]:.4f}；"
              f"PICP={picp(yva, lower, upper):.3f} MPIW={mpiw(lower, upper):.3f}")
        self.assertEqual(n_bad, 0, "存在 lower<=median<=upper 不成立的样本")
        self.assertTrue(np.all(np.isfinite(median)))
        # 训练应确实降低了 pinball 损失
        self.assertLess(float(np.mean(hist["train_loss"][-5:])),
                        float(np.mean(hist["train_loss"][:5])), "pinball 损失未下降")

    def test_monotonicity_penalty_gradient(self):
        """软排序惩罚的解析梯度与中心差分一致（weight>0 时才起作用）.

        注意 ``max(0, gap)`` 在 ``gap = 0`` 处有**拐点**，中心差分跨过拐点会给出
        1/2 斜率而与解析次梯度不符（这正是 ReLU 那类不可导点的同一个坑）。
        故测试数据刻意避开 ``gap = 0``，并让扰动幅度远小于最小间隔。
        """
        yp = np.array([[1.0, 0.5, 2.0], [0.0, -1.0, -2.0]])   # 第 1 行第 1 对交叉
        w = 0.7
        self.assertEqual(int(np.sum(yp[:, :-1] - yp[:, 1:] == 0.0)), 0,
                         "测试数据不应含 gap==0 的拐点")
        g = monotonicity_penalty_backward(yp, w)
        num = np.zeros_like(yp)
        for i in range(yp.shape[0]):
            for k in range(yp.shape[1]):
                o = yp[i, k]
                yp[i, k] = o + 1e-8
                lp = monotonicity_penalty(yp, w)
                yp[i, k] = o - 1e-8
                lm = monotonicity_penalty(yp, w)
                yp[i, k] = o
                num[i, k] = (lp - lm) / 2e-8
        self.assertLess(_rel_err(g, num), 1e-6)
        self.assertEqual(monotonicity_penalty(yp, 0.0), 0.0, "weight=0 时不应有惩罚")
        # 有交叉时惩罚为正；完全单调时惩罚为 0
        self.assertGreater(monotonicity_penalty(yp, w), 0.0)
        self.assertEqual(monotonicity_penalty(np.array([[0.0, 1.0, 2.0]]), w), 0.0)

    def test_quantile_head_uses_pinball_and_regression_uses_mse(self):
        """两种头的损失函数选择正确（回归 MSE / 分位数 pinball）."""
        mq = CNNLSTM(in_ch=2, T=6, conv_ch=(2, 2), lstm_hidden=2, hidden=2,
                     head="quantile", dropout=0.0, seed=1)
        mr = CNNLSTM(in_ch=2, T=6, conv_ch=(2, 2), lstm_hidden=2, hidden=2,
                     head="regression", dropout=0.0, seed=1)
        self.assertEqual(mq.n_out, 3)
        self.assertEqual(mr.n_out, 1)
        y = np.array([[1.0], [2.0]])
        yp = np.array([[1.5, 1.0, 2.0], [2.5, 2.0, 3.0]])
        self.assertAlmostEqual(mq.loss(y, yp), pinball_loss(y, yp, (0.1, 0.5, 0.9)), places=12)
        self.assertAlmostEqual(mr.loss(y, yp[:, :1]), mse_loss(y, yp[:, :1]), places=12)
        np.testing.assert_allclose(mr.loss_backward(y, yp[:, :1]),
                                   mse_loss_backward(y, yp[:, :1]), rtol=1e-12)

    def test_cross_penalty_hook_adds_to_loss_and_gradient(self):
        """``cross_penalty>0`` 时软惩罚确实叠加到损失与梯度上（默认 0 时不干扰）."""
        m = CNNLSTM(in_ch=2, T=6, conv_ch=(2, 2), lstm_hidden=2, hidden=2,
                    head="quantile", dropout=0.0, seed=1)
        y = np.array([[1.0], [2.0]])
        yp = np.array([[1.5, 1.0, 2.0], [2.5, 2.0, 3.0]])     # 两行都发生交叉
        base_loss = m.loss(y, yp)
        base_grad = m.loss_backward(y, yp).copy()
        m.cross_penalty = 0.5
        new_loss = m.loss(y, yp)
        new_grad = m.loss_backward(y, yp)
        self.assertGreater(new_loss, base_loss, "cross_penalty 应增大损失")
        np.testing.assert_allclose(new_grad - base_grad,
                                   monotonicity_penalty_backward(yp, 0.5), rtol=1e-12)
        # cross_penalty 必须被写进 meta 并在 load 时恢复
        self.assertEqual(m.config()["cross_penalty"], 0.5)

    def test_fit_label_scaling_roundtrip(self):
        """``fit(y_mean, y_std)`` 的标签标准化路径：反变换后 RMSE 与 target 同量纲."""
        rng = np.random.default_rng(71)
        Xtr = rng.normal(size=(48, 12, 3))
        ytr = 100.0 + 20.0 * Xtr[:, :, 0].mean(axis=1)       # 量纲 ~100
        Xva = rng.normal(size=(24, 12, 3))
        yva = 100.0 + 20.0 * Xva[:, :, 0].mean(axis=1)
        m = CNNLSTM(in_ch=3, T=12, conv_ch=(8, 8), lstm_hidden=6, hidden=10,
                    dropout=0.0, seed=4)
        hist = fit(m, Xtr, ytr, Xva, yva, epochs=40, batch_size=16, lr=5e-3,
                   clip_value=5.0, seed=0, verbose=False, y_mean=100.0, y_std=20.0)
        self.assertAlmostEqual(m.norm["y_mean"], 100.0, places=12)
        self.assertAlmostEqual(m.norm["y_std"], 20.0, places=12)
        yhat, = predict(m, Xva)
        # 预测与真值同量纲（标准化被内部处理），RMSE 与基线比较才有意义
        r_model = rmse(yva, yhat)
        r_base = rmse(yva, np.full_like(yva, ytr.mean()))
        print(f"    [y-scale] 标准化标签训练后 val RMSE={r_model:.4f}（基线 {r_base:.4f}，"
              f"train_loss 首/末 = {hist['train_loss'][0]:.4f}/{hist['train_loss'][-1]:.4f}）")
        self.assertTrue(90.0 < float(np.mean(yhat)) < 110.0, "预测均值应回到标签量纲")
        self.assertLess(r_model, 0.8 * r_base)


# ===========================================================================
# 5. 过拟合单批数据
# ===========================================================================
class TestOverfit(unittest.TestCase):
    def test_overfit_eight_samples(self):
        """8 个样本、300 步，训练损失降到初始值的 5% 以下（证明反向传播无误）."""
        rng = np.random.default_rng(41)
        X = rng.normal(size=(8, 16, 4))
        y = np.array([5.0, 12.0, 30.0, 48.0, 60.0, 88.0, 100.0, 120.0])
        model = CNNLSTM(in_ch=4, T=16, conv_ch=(8, 8), lstm_hidden=8, hidden=16,
                        head="regression", dropout=0.0, seed=5)
        hist = fit(model, X, y, epochs=300, batch_size=8, lr=1e-2,
                   clip_value=5.0, seed=0, verbose=False)
        first, last = hist["train_loss"][0], hist["train_loss"][-1]
        print(f"    [overfit] 初始 loss = {first:.6f} -> 最终 loss = {last:.6f} "
              f"（比值 {last / first:.4%}）；梯度全局范数 max = "
              f"{max(hist['grad_norm']):.3e}（clip_value=5.0）")
        self.assertLess(last, 0.05 * first,
                        f"过拟合失败：{last:.6f} 未降到 {0.05 * first:.6f} 以下")
        self.assertTrue(np.all(np.isfinite(hist["train_loss"])), "损失出现 NaN/Inf")
        # Adam.step 返回的是**裁剪前**的全局梯度范数（用于诊断梯度爆炸）；
        # 这里断言它有限且没有变成 NaN/Inf —— 训练本身能下降就证明裁剪生效了。
        self.assertTrue(np.all(np.isfinite(hist["grad_norm"])), "梯度范数出现 NaN/Inf")
        self.assertLess(max(hist["grad_norm"]), 1e8, "梯度范数异常巨大，疑似梯度爆炸")


# ===========================================================================
# 6. 保存 / 加载一致性
# ===========================================================================
class TestSaveLoad(unittest.TestCase):
    """``save`` / ``load`` 的一致性（写在**工作区**临时目录，见 ``WORKDIR_TMP`` 注释）."""

    def setUp(self):
        self.dir = WORKDIR_TMP
        self.dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_save_load_forward_identical(self):
        """``save`` 后 ``load``，同一输入前向输出**逐元素一致**（rtol=1e-10）."""
        rng = np.random.default_rng(51)
        X = rng.normal(size=(5, 12, 4))
        for head in ("regression", "quantile"):
            model = CNNLSTM(in_ch=4, T=12, conv_ch=(6, 8), lstm_hidden=6, hidden=10,
                            head=head, dropout=0.3, seed=13)
            model.norm = {"feat_mean": [0.0] * 4, "feat_std": [1.0] * 4, "T": 12, "F": 4}
            y0 = model.forward(X, training=False)
            path = self.dir / f"m_{head}.npz"
            saved = model.save(path)
            self.assertTrue(saved.exists(), "save 未生成 .npz 文件")
            back = CNNLSTM.load(path)
            y1 = back.forward(X, training=False)
            np.testing.assert_allclose(y1, y0, rtol=1e-10, atol=0.0,
                                       err_msg=f"head={head} 加载后前向输出不一致")
            # meta 必须带回结构超参 + 归一化统计量
            self.assertEqual(back.head, head)
            self.assertEqual(back.conv_ch, (6, 8))
            self.assertEqual(back.lstm_hidden, 6)
            self.assertEqual(back.norm["T"], 12)
            self.assertEqual(len(back.norm["feat_std"]), 4)
            # 参数逐个逐位一致
            for (n0, a0), (n1, a1) in zip(model.params(), back.params()):
                self.assertEqual(n0, n1)
                np.testing.assert_array_equal(a0, a1, err_msg=f"参数 {n0} 不一致")
            # 预测器输出也一致
            self.assertTrue(np.allclose(predict(model, X)[0], predict(back, X)[0], rtol=1e-12))

    def test_load_reconstructs_ablation_models(self):
        """``CNNOnly`` / ``LSTMOnly`` 也要能从 meta 重建并保持一致."""
        rng = np.random.default_rng(52)
        X = rng.normal(size=(3, 10, 3))
        for cls in (CNNOnly, LSTMOnly):
            model = cls(in_ch=3, T=10, dropout=0.0, seed=2)
            y0 = model.forward(X)
            p = model.save(self.dir / f"{cls.__name__}.npz")
            back = cls.load(p)
            np.testing.assert_allclose(back.forward(X), y0, rtol=1e-10)


# ===========================================================================
# 7. 数值稳定性（实测问题与处理方式）
# ===========================================================================
class TestNumericalStability(unittest.TestCase):
    def test_stable_sigmoid_tanh_softplus_no_overflow(self):
        """极值输入下不得出现 NaN/Inf（LSTM 前激活可到 ±100）.

        实测问题：朴素 ``1/(1+exp(-x))`` 在 ``x = -1000`` 时 ``exp(1000)`` 溢出为 inf，
        ``x = 1000`` 时 ``tanh`` 的 ``(e^x-e^{-x})/(e^x+e^{-x})`` 变成 ``inf/inf = NaN``，
        ``softplus`` 在 ``x = -1000`` 时 ``log1p(exp(-1000))`` 会因为 ``exp`` 下溢得到
        ``-inf``（本实现的分段公式避免了这两类问题）。
        """
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            x = np.array([-1e3, -100.0, -30.0, 0.0, 30.0, 100.0, 1e3])
            s, t, sp = sigmoid(x), tanh(x), softplus(x)
            self.assertTrue(np.all(np.isfinite(s)), "sigmoid 出现非有限值")
            self.assertTrue(np.all(np.isfinite(t)), "tanh 出现非有限值")
            self.assertTrue(np.all(np.isfinite(sp)), "softplus 出现非有限值")
        # 与 np.tanh / 稳定参考式对比（极端端点上尾数可能下溢到 0，故给 atol）
        ref_s = 1.0 / (1.0 + np.exp(-np.clip(x, -700.0, 700.0)))
        np.testing.assert_allclose(s, ref_s, rtol=1e-12, atol=1e-300)
        np.testing.assert_allclose(t, np.tanh(x), rtol=1e-12, atol=1e-16)
        ref_sp = np.where(x > 0, x + np.log1p(np.exp(-np.abs(x))),
                          np.log1p(np.exp(-np.abs(x))))
        np.testing.assert_allclose(sp, ref_sp, rtol=1e-12, atol=1e-300)
        # 饱和端的精确性：sigmoid(±30) 必须是 0/1 且不过冲
        self.assertEqual(float(sigmoid(np.array([60.0]))[0]), 1.0)
        self.assertEqual(float(tanh(np.array([60.0]))[0]), 1.0)

    def test_lstm_long_sequence_no_nan(self):
        """长序列 + 大量级输入下 LSTM 前向/反向不产生 NaN（梯度有界）."""
        rng = np.random.default_rng(61)
        x = rng.normal(scale=5.0, size=(4, 120, 6))       # 长度 120 的长序列
        m = LSTM(6, 8, rng, "lstm")
        h = m.forward(x)
        self.assertTrue(np.all(np.isfinite(h)))
        dx = m.backward(np.ones_like(h))
        self.assertTrue(np.all(np.isfinite(dx)))
        gnorm = math.sqrt(sum(float(np.sum(g ** 2)) for _n, g in m.grads()))
        print(f"    [stability] 长度 120、输入 scale=5 时 LSTM 梯度全局范数 = {gnorm:.4e}")
        self.assertTrue(np.isfinite(gnorm))

    def test_dropout_p_is_validated(self):
        with self.assertRaises(ValueError):
            Dropout(1.0)
        with self.assertRaises(ValueError):
            Dropout(-0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
