"""纯 numpy 手写 RUL 预测网络（1D-CNN / LSTM / CNN-LSTM + 分位数回归）.

本模块用 numpy 从零实现前向与反向传播，**不依赖 torch / tensorflow / jax / sklearn**，
用于 C-MAPSS 类多传感器退化序列的剩余寿命(RUL)回归与区间预测。

文献依据（``research/notes-B-dl-rul-and-benchmarks.md``，下文简称 notes-B）
-----------------------------------------------------------------------
[1] Li X, Ding Q, Sun J-Q. Remaining useful life estimation in prognostics using deep
    convolution neural networks. Reliability Engineering & System Safety, 2018,
    172: 1-11.  DOI: 10.1016/j.ress.2017.11.021
    —— notes-B §1.1：**多层 1D-CNN 直接在原始多传感器时间序列上做 RUL 回归**，
    无需手工特征与显式 RUL 标签构造。本模块 ``CNNOnly`` / ``CNNLSTM`` 的卷积主干
    即该结构风格。（⚠️ notes-B 明确标注：该文的具体层数/核尺寸/窗口长度原文未能核验，
    故此处超参只采用 notes-B §1.1b 中**可核验**的替代来源。）
[2] Galchar S, Goel A, Kanu S. Remaining Useful Life Estimation for Turbofan Engines:
    A Comparative Study of Classical, CNN, and LSTM Approaches. arXiv:2604.27234.
    —— notes-B §1.1b（✅ 全文可核验）给出可直接落地的结构：
      * 1D CNN：3 层 Conv1D(kernel=3)，通道 14→32→64→64，Dropout(0.3)，损失 **MSE**；
      * LSTM：单层 LSTM，**隐藏维 32**，取**最后时间步 h_T**，损失 **MSE**；
      * 预处理：分段线性 RUL 标签，**上限截断 MAX_RUL = 130**；z-score 标准化
        （**仅在训练集上拟合**）；**滑动窗口 = 30 周期**，stride = 1；
      * 消融结论：4 层更深 CNN 反而更差 —— **样本量小时正则化比加深网络更有效**。
    —— 本模块的通道数（32→64）、LSTM 隐藏维（32）、Dropout(0.3)、取 h_T、
    窗口 30 与"训练用 MSE"全部对齐该来源。
[3] Zheng S, Ristovski K, Farahat A, Gupta C. Long Short-Term Memory Network for
    Remaining Useful Life estimation. IEEE ICPHM 2017: 88-95.
    DOI: 10.1109/ICPHM.2017.7998311  —— notes-B §1.2：deep LSTM 直接对原始传感器
    序列建模，在 NASA 非对称评分下优于 CNN/浅层方法（该评分对**高估 RUL** 惩罚更重）。
[4] Saxena A, Celaya J, Saha B, Saha S, Goebel K. On applying the prognostic performance
    metrics. Annual Conference of the PHM Society, 2009, 1(1).  —— notes-B §6.1/§6.2：
    RMSE = sqrt(mean((ŷ-y)²))，NASA PHM08 非对称 Score
    ``s = exp(-d/13)-1 (d<0); exp(d/10)-1 (d>=0), d = ŷ - y``。
    ⚠️ notes-B §6.2 的**重要警告**：Score 会被少量"高估离群点"主导（指数放大），
    因此本模块 **训练损失一律用 MSE**，Score 只在 :mod:`phm.metrics` 中作为**评估**
    指标成对报告（与 notes-B §0 快速结论表一致）。
[5] Gal Y, Ghahramani Z. Dropout as a Bayesian Approximation: Representing Model
    Uncertainty in Deep Learning. ICML 2016. arXiv:1506.02142  —— notes-B §2.1：
    训练时 Dropout、**推理时一般关闭**；若要 MC-Dropout 不确定性，可在推理时打开。
[6] Lakshminarayanan B, Pritzel A, Blundell C. Simple and Scalable Predictive Uncertainty
    Estimation using Deep Ensembles. NeurIPS 2017. arXiv:1612.01474
    —— notes-B §2.1/§2.2：训练 m 个**仅随机初始化 + shuffle 不同**的网络，
    集成均值 ``r̂ = (1/m)Σ r̂_i``、经验标准差
    ``û_ESD = sqrt((1/m)Σ(r̂_i - r̂)²)`` 作为**认知(epistemic)不确定性**；
    配合分位数/高斯 NLL 头给出**偶然(aleatoric)不确定性**，用 PICP/MPIW 验收。
    —— 本模块通过 ``seed`` 参数支持多随机种子集成；分位数头给出区间。
[7] Koenker R, Bassett G. Regression Quantiles. Econometrica, 1978, 46(1): 33-50.
    DOI: 10.2307/1913643  —— 分位数回归（pinball / quantile loss）原始出处::

        rho_tau(u) = u * (tau - 1{u < 0}),   u = y - y_hat
        L_pinball  = (1/(N*K)) * sum_i sum_k rho_{tau_k}(y_i - yhat_{i,k})

    —— 用于 RUL 预测区间：notes-B §2.2 的 LSTM + 分位数回归路线
    （*Sensors* 26(7):2249，notes-B 核验状态 ⛔ 正文 403，仅片段核验到
    ``MPIW = (1/N)Σ(Û_i − L̂_i)``；故本模块只引用其"LSTM+分位数回归+PICP/MPIW"
    的方法路线，不复述其未核验数值。）
[8] Saxena A, Celaya J, Balaban E, Goebel K, Saha B, Saha S, Schwabacher M. Metrics for
    offline evaluation of prognostic performance. IJPHM, 2010, 1(1): 4-23.  —— notes-B
    §6.2(4)(5)：PICP = (1/N)Σ1[L_i <= y_i <= U_i]（应接近名义置信水平）、
    MPIW = (1/N)Σ(Û_i − L̂_i)（同覆盖率下越小越好）。
[9] Kingma D P, Ba J. Adam: A Method for Stochastic Optimization. ICLR 2015.
    arXiv:1412.6980  —— 一阶/二阶矩估计 + 偏差校正::

        m_t = b1*m_{t-1} + (1-b1)*g_t,      v_t = b2*v_{t-1} + (1-b2)*g_t^2
        m_hat = m_t/(1-b1^t),               v_hat = v_t/(1-b2^t)
        theta <- theta - lr * m_hat / (sqrt(v_hat) + eps)

[10] Pascanu R, Mikolov T, Bengio Y. On the difficulty of training recurrent neural
    networks. ICML 2013: 1310-1318.  —— **梯度爆炸**与梯度裁剪
    ``g <- g * min(1, clip_value/||g||)``（本模块 ``Adam.step`` 与 ``fit`` 均实现）。

引用编号对照
------------
上文方括号 ``[n]`` 指**本模块**的参考文献编号（1-10）；``notes-B`` 指
``research/notes-B-dl-rul-and-benchmarks.md``，其后若再跟 ``[n]`` 则表示
**该笔记自己的编号**（例如 ``notes-B §1.1b[2]`` 指笔记的参考文献 2 = Galchar 等）。
两者编号不同，正文中凡引用具体结论处均同时给出「章节 + 内容摘要」，避免歧义。

网络结构（主模型 ``CNNLSTM``，head='regression' 时输出 1 维）::

    输入 X: (B, T, F)          B=批大小, T=窗口长度(建议 30), F=传感器/特征通道数
      |
      +-- 转置 (B, F, T) ----------------------------------------+
      |                                                          |
      |  [CNN 分支]                        [LSTM 分支]            |
      |  Conv1d(F -> 32, k=3)              LSTM(F -> hidden=32)   |
      |  ReLU                              （取最后一步 h_T）    |
      |  Conv1d(32 -> 64, k=3)             h_T : (B, 32)         |
      |  ReLU                                                    |
      |  全局平均池化(时间轴) -> (B, 64)                          |
      |                                                          |
      +-----------------> 拼接 concat ----------------------------+
                          (B, 96)
                            |
                   Dense(96 -> 64) + ReLU + Dropout(0.3)
                            |
                   Dense(64 -> 1)      -> y_hat : (B, 1)   [head='regression']
                   Dense(64 -> 3)      -> q_hat : (B, 3)   [head='quantile']
                                          对应分位数 tau = 0.1 / 0.5 / 0.9

  消融变体：
    ``CNNOnly`` : 只用 CNN 分支 + 同一个回归头（去掉 LSTM 拼接），输入 (B, T, F)
    ``LSTMOnly``: 只用 LSTM 分支（取 h_T）+ 回归头，输入 (B, T, F)

形状约定（全部函数注释中给出）
------------------------------
- 序列输入统一为 ``(B, T, F)``；卷积内部为 ``(B, C, T)``。
- 卷积为 **VALID**（无 padding）、``stride=1``：
  ``(B, C_in, T) -Conv1d(k) -> (B, C_out, T-k+1)``（见 §"向量化 im2col"）。
- LSTM 门 ``z = x_t Wx + h_{t-1} Wh + b``，``z`` 形状 ``(B, 4H)``，
  四段顺序固定为 **[i, f, o, g]**。

为什么不直接用 PyTorch（重要）
------------------------------
1. **本机离线且无 torch**：``algo`` 目录下的既有实现（``wiener.py``、``metrics.py``）
   都只依赖 numpy（见 ``phm/__init__.py`` "本包只依赖 numpy"），且 ``phm.serve`` 是
   stdlib HTTP 服务。整个算法包要求能在**无外网、无 GPU、无深度学习框架**的环境里
   从零复现实验，因此这里用 numpy 手写全部前向/反向传播。
2. **可验证性**：手写实现让"梯度是否正确"成为**可当场实测的命题** ——
   ``tests/test_nn.py`` 对 Dense / Conv1d / LSTM / 完整 CNNLSTM 的**每一个参数张量**
   做**中心差分数值梯度校验**（相对误差 < 1e-5）。用 PyTorch 时这一步被 autograd
   封装，无法独立验证。
3. **定位 = 方法验证与基线**：本实现用于**方法验证（正确性）与论文基线对照**，
   不追求训练吞吐。**生产环境建议用 PyTorch 实现完全相同的结构**，
   并直接加载本项目 ``.npz`` 保存的超参数（``save`` 写入的 ``meta`` JSON 中已记录
   结构超参与归一化统计量，可直接用于构建等价的 ``nn.Module``），
   两者参数可逐张量迁移。

数值稳定性处理（实测发现的问题见 ``tests/test_nn.py`` 的说明）
-------------------------------------------------------------
- ``sigmoid`` / ``tanh`` / ``softplus`` 全部做**分段稳定化**，避免 ``exp`` 溢出警告
  与 ``inf/inf -> NaN``（LSTM 门在初始化阶段前激活可能到 ±30 量级）。
- LSTM 反向传播用 ``dh = do * tanh(c)``、``dc += do * o * dtanh(c)`` 的标准链式，
  并在 ``c_t`` 上按 ``(B,H)`` 逐时间步回传，避免"先算 c 序列再整体反传"的隐式展开。
- ``Adam`` 与 ``fit`` 都做**全局 L2 范数梯度裁剪**[10]，防 RNN 梯度爆炸。
- 分位数头输出**不做硬单调参数化**（保持解析梯度与数值梯度严格一致，便于校验），
  而是在**推理期排序**保证 ``lower <= median <= upper``；训练期另加**软排序惩罚**
  ``soft_cross`` 抑制分位数交叉（crossing）。

本机实测结果（2026-02，``tests/test_nn.py`` 30 项全部通过）
----------------------------------------------------------
- **逐参数数值梯度**：Dense/Conv1d/LSTM/CNNLSTM（含分位数头、CNNOnly、LSTMOnly、
  ``return_sequence=True``、以及"输入梯度 ``dx``"）全部通过，相对误差落在
  ``5e-12 ~ 2.1e-6``，远小于 1e-5 的判据。
- **梯度爆炸（真实存在）**：全精度 float64 下，CNN 主干的全局梯度范数在前几个
  epoch 仍可达 ``1e3~1e5`` 量级（实测 max ``1.29e4``（关闭裁剪）/ ``1.29e5``（开启裁剪）），
  但**未出现 NaN/Inf**；``clip_value=5.0`` 的全局范数裁剪把有效步长限制住，
  30 epoch 后 val RMSE 由 18.80（不裁剪）降到 17.52（裁剪），说明裁剪不只是"安全网"，
  也是收敛质量的组成部分。
- **端到端**：合成解析任务（``x_f(t)=a_f (t/T)^1.3+噪声``、``RUL=T-t`` 截断 125）
  上 CNNLSTM val RMSE **17.52** vs 朴素均值基线 **40.13**（比值 0.437 < 0.8），
  CNNOnly 17.67、LSTMOnly 18.24 同样显著优于基线。
- **过拟合 8 样本**：300 步把训练损失从 4900.57 压到 0.209（**0.0043%**），
  等价于对反向传播正确性的端到端压力测试。
- **保存/加载**：``rtol=1e-10`` 前向逐元素一致（实测为**逐位相同**）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    # 单层
    "Dense", "Conv1d", "LSTM", "Dropout", "ReLU", "GlobalAvgPool1d",
    # 损失
    "mse_loss", "mse_loss_backward", "pinball_loss", "pinball_loss_backward",
    "monotonicity_penalty",
    # 模型
    "ModelBase", "CNNLSTM", "CNNOnly", "LSTMOnly", "build_model",
    # 优化 / 训练 / 预测
    "Adam", "fit", "predict", "evaluate",
    # 工具
    "sigmoid", "tanh", "softplus", "im2col", "col2im", "clip_global_norm",
    "set_dropout_seeds",
]

# ===========================================================================
# 0. 数值稳定的逐元素函数
# ===========================================================================
_EXP_CLIP = 60.0   # exp 的自变量上限（exp(60)≈1.1e26，float64 安全，且不产生 inf）


def sigmoid(x: np.ndarray) -> np.ndarray:
    """数值稳定的 sigmoid ``1/(1+e^{-x})``（张量形状任意，逐元素）。

    分段实现避免 ``exp`` 溢出::

        x >= 0:  1/(1+e^{-x})
        x <  0:  e^{x}/(1+e^{x})      （e^x 在 x<0 时有界）
    """
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x)
    pos = x >= 0.0
    neg = ~pos
    out[pos] = 1.0 / (1.0 + np.exp(-x[pos]))
    ex = np.exp(x[neg])
    out[neg] = ex / (1.0 + ex)
    return out


def tanh(x: np.ndarray) -> np.ndarray:
    """数值稳定的 tanh，恒等式 ``tanh(x) = 1 - 2/(e^{2x}+1)``（大 |x| 时无溢出）."""
    x = np.asarray(x, dtype=float)
    e = np.exp(-2.0 * np.clip(x, -_EXP_CLIP, _EXP_CLIP))
    return (1.0 - e) / (1.0 + e)


def softplus(x: np.ndarray) -> np.ndarray:
    """数值稳定的 softplus ``log(1+e^x)``.

    分段实现（``|x| > 60`` 时 ``log1p`` 的贡献低于双精度分辨率，直接取渐近式）::

        x > +60:  x                 （因为 log(1+e^x) ≈ x）
        x < -60:  e^x               （因为 log(1+e^x) ≈ e^x）
        否则    :  log1p(e^{-|x|}) + max(x, 0)
    """
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x)
    hi = x > _EXP_CLIP
    lo = x < -_EXP_CLIP
    mid = ~(hi | lo)
    out[hi] = x[hi]
    out[lo] = np.exp(x[lo])
    xm = x[mid]
    out[mid] = np.log1p(np.exp(-np.abs(xm))) + np.maximum(xm, 0.0)
    return out


def clip_global_norm(grads: Sequence[np.ndarray], clip_value: Optional[float]) -> float:
    """按**全局 L2 范数**做梯度裁剪（Pascanu et al. 2013[10]）.

    计算 ``||g|| = sqrt(Σ_l ||g_l||_F^2)``；若 ``clip_value`` 非空且 ``||g|| > clip_value``，
    则**原地**把所有梯度乘以 ``clip_value/||g||``。返回裁剪前的全局范数（用于日志/诊断）。
    """
    total = 0.0
    for g in grads:
        total += float(np.sum(np.asarray(g, dtype=float) ** 2))
    norm = float(np.sqrt(total))
    if clip_value is not None and clip_value > 0 and norm > clip_value:
        scale = float(clip_value) / (norm + 1e-12)
        for g in grads:
            g *= scale
    return norm


# ===========================================================================
# 1. 卷积的 im2col / col2im（向量化）
# ===========================================================================
def _windows(a: np.ndarray, k: int) -> np.ndarray:
    """在最后一维上做**非重叠滑窗**的视图：``(..., T) -> (..., T-k+1, k)``.

    纯 stride tricks，不复制数据；后续 ``add.at`` / 赋值都会写回原数组。
    """
    from numpy.lib.stride_tricks import as_strided

    t = a.shape[-1]
    if t < k:
        raise ValueError(f"序列长度 {t} 小于卷积核 {k}（VALID 卷积不可用）")
    shape = a.shape[:-1] + (t - k + 1, k)
    strides = a.strides[:-1] + (a.strides[-1], a.strides[-1])
    return as_strided(a, shape=shape, strides=strides)


def im2col(x: np.ndarray, k: int) -> np.ndarray:
    """``(B, C, T) -> (B, C*k, T-k+1)``：把每个长度为 k 的感受野展开成一列.

    列内元素顺序为 ``(c, j)``（先通道后核位置），与 ``W`` 的形状 ``(C_out, C_in, k)``
    展平后的 ``(C_out, C_in*k)`` 一一对应，因此::

        Conv1d:  y[b, o, p] = sum_{c,j} W[o, c, j] * cols[b, (c,j), p] + bias[o]
    """
    if x.ndim != 3:
        raise ValueError(f"im2col 需要 (B, C, T) 三维输入，收到 {x.shape}")
    b, c, t = x.shape
    cols = _windows(x, k)                       # (B, C, T-k+1, k)
    cols = np.ascontiguousarray(np.transpose(cols, (0, 1, 3, 2)))   # (B, C, k, T-k+1)
    return cols.reshape(b, c * k, t - k + 1)


def col2im(cols: np.ndarray, k: int, t: int) -> np.ndarray:
    """``im2col`` 的伴随（adjoint）：``(B, C*k, T-k+1) -> (B, C, T)``.

    重叠位置的梯度必须**累加**（用 ``np.add.at`` 保证重复索引正确求和），
    这是 VALID 卷积反向传播中最容易写错的一步。
    """
    b, ck, p = cols.shape
    c = ck // k
    out = np.zeros((b, c, t), dtype=float)
    cols4 = cols.reshape(b, c, k, p)
    for j in range(k):
        # j=0 时目标区间互不重叠，可直接赋值（快路径）
        if j == 0:
            out[:, :, :p] = cols4[:, :, 0, :]
        else:
            np.add.at(out, (slice(None), slice(None), slice(j, j + p)), cols4[:, :, j, :])
    return out


# ===========================================================================
# 2. 层（参数化算子）
# ===========================================================================
class ReLU:
    """ReLU 激活 ``y = max(x, 0)``.

    反向：``dL/dx = dL/dy * 1{x > 0}``。
    注意用**严格大于 0** 的掩码：``x == 0`` 处函数不可导，中心差分给出斜率 1/2，
    若在此处取 ``1{x >= 0}`` 会让数值梯度校验失败（这正是单侧差分不如中心差分可靠的原因）。
    """

    __slots__ = ("_mask",)

    def __init__(self) -> None:
        self._mask: Optional[np.ndarray] = None

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: 形状任意（本模块中为 ``(B, C, T)`` 或 ``(B, H)``），返回同形状."""
        self._mask = (x > 0)
        return np.where(self._mask, x, 0.0)

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy 与 forward 输出同形状，返回 dx 同形状."""
        return dy * self._mask


class Dense:
    """全连接层 ``y = x W + b``.

    形状约定
    --------
    - ``x``: ``(B, D_in)``            （也支持 ``(D_in,)`` 单样本）
    - ``W``: ``(D_in, D_out)``        （PyTorch ``nn.Linear`` 的行主序约定）
    - ``b``: ``(D_out,)``，广播到 batch 维
    - ``y``: ``(B, D_out)``

    反向（``dy`` 形状 ``(B, D_out)``）::

        dW = x^T dy          (D_in, D_out)
        db = sum_b dy        (D_out,)            （沿 batch 求和）
        dx = dy W^T          (B, D_in)

    初始化：Glorot/Xavier 均匀 ``U(-a, a), a = sqrt(6/(D_in+D_out))``
    （Glorot & Bengio, AISTATS 2010）—— 保持前向激活与反向梯度的方差一致。
    """

    def __init__(self, d_in: int, d_out: int, rng: Optional[np.random.Generator] = None,
                 name: str = "dense") -> None:
        rng = np.random.default_rng(0) if rng is None else rng
        a = float(np.sqrt(6.0 / (d_in + d_out)))
        self.W = rng.uniform(-a, a, size=(d_in, d_out))
        self.b = np.zeros(d_out)
        self.name = name
        self._x: Optional[np.ndarray] = None
        self.dW = np.zeros_like(self.W)
        self.db = np.zeros_like(self.b)

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, D_in)`` -> y: ``(B, D_out)``."""
        x = np.asarray(x, dtype=float)
        self._x = x
        return x @ self.W + self.b

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, D_out)`` -> dx: ``(B, D_in)``，同时累积 dW/db."""
        dy = np.asarray(dy, dtype=float)
        self.dW = self._x.T @ dy
        self.db = np.sum(dy, axis=0)
        return dy @ self.W.T

    def params(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.W", self.W), (f"{self.name}.b", self.b)]

    def grads(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.W", self.dW), (f"{self.name}.b", self.db)]

    #: 单层模型（Dense/Conv1d/LSTM）也提供与 ModelBase 一致的命名梯度接口，
    #: 使梯度校验工具可以对"单层"和"整模型"用同一套代码。
    named_grads = grads


class Conv1d:
    """一维卷积（VALID，``stride = 1``，无 padding）.

    形状约定
    --------
    - ``x``: ``(B, C_in, T)``
    - ``W``: ``(C_out, C_in, k)``      （PyTorch ``nn.Conv1d`` 约定）
    - ``b``: ``(C_out,)``
    - ``y``: ``(B, C_out, T - k + 1)``

    前向（用 im2col 变成一次 GEMM）::

        cols       = im2col(x, k)          (B, C_in*k, P),  P = T-k+1
        Wf         = W.reshape(C_out, C_in*k)
        y          = einsum('op,bpn->bon', Wf, cols) + b[None, :, None]

    反向（``dy`` 形状 ``(B, C_out, P)``）::

        dWf        = einsum('bon,bpn->op', dy, cols)      -> dW (C_out, C_in, k)
        db         = sum_{b,n} dy                          -> (C_out,)
        dcols      = einsum('op,bon->bpn', Wf, dy)         (B, C_in*k, P)
        dx         = col2im(dcols, k, T)                   (B, C_in, T)

    输出长度严格为 ``T - k + 1``（VALID），因此串联两层 k=3 后长度从 30 → 26。
    全局平均池化对时间长度不敏感，故无需 padding 对齐。

    初始化：He/Kaiming 均匀（He et al., ICCV 2015）``U(-a, a), a = sqrt(6/(fan_in))``，
    ``fan_in = C_in * k``，配合 ReLU 保持方差。
    """

    def __init__(self, c_in: int, c_out: int, k: int = 3,
                 rng: Optional[np.random.Generator] = None, name: str = "conv") -> None:
        rng = np.random.default_rng(0) if rng is None else rng
        fan_in = c_in * k
        a = float(np.sqrt(6.0 / fan_in))
        self.W = rng.uniform(-a, a, size=(c_out, c_in, k))
        self.b = np.zeros(c_out)
        self.k = int(k)
        self.name = name
        self._cols: Optional[np.ndarray] = None
        self._t: int = 0
        self.dW = np.zeros_like(self.W)
        self.db = np.zeros_like(self.b)

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, C_in, T)`` -> y: ``(B, C_out, T-k+1)``（VALID）."""
        x = np.asarray(x, dtype=float)
        if x.ndim != 3:
            raise ValueError(f"Conv1d 需要 (B, C_in, T) 三维输入，收到 {x.shape}")
        self._t = x.shape[2]
        self._cols = im2col(x, self.k)                       # (B, C_in*k, P)
        wf = self.W.reshape(self.W.shape[0], -1)             # (C_out, C_in*k)
        y = np.einsum("op,bpn->bon", wf, self._cols)
        return y + self.b[None, :, None]

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, C_out, T-k+1)`` -> dx: ``(B, C_in, T)``."""
        dy = np.asarray(dy, dtype=float)
        wf = self.W.reshape(self.W.shape[0], -1)
        dWf = np.einsum("bon,bpn->op", dy, self._cols)       # (C_out, C_in*k)
        self.dW = dWf.reshape(self.W.shape)
        self.db = np.sum(dy, axis=(0, 2))                    # (C_out,)
        dcols = np.einsum("op,bon->bpn", wf, dy)             # (B, C_in*k, P)
        return col2im(dcols, self.k, self._t)

    def params(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.W", self.W), (f"{self.name}.b", self.b)]

    def grads(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.W", self.dW), (f"{self.name}.b", self.db)]

    named_grads = grads          # 与 ModelBase 的命名梯度接口一致（见 Dense.grads）


class GlobalAvgPool1d:
    """沿时间轴的全局平均池化 ``y[b, c] = (1/T) Σ_t x[b, c, t]``.

    形状：``(B, C, T) -> (B, C)``。
    反向：梯度**均分**到所有时间步 ``dx[b, c, t] = dy[b, c] / T``。
    """

    __slots__ = ("_t",)

    def __init__(self) -> None:
        self._t = 0

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, C, T)`` -> y: ``(B, C)``."""
        self._t = x.shape[2]
        return np.mean(x, axis=2)

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, C)`` -> dx: ``(B, C, T)``."""
        return np.repeat(dy[:, :, None], self._t, axis=2) / float(self._t)


class LSTM:
    """标准 LSTM 单元（Hochreiter & Schmidhuber, Neural Computation 1997）.

    形状约定
    --------
    - 输入序列 ``x``: ``(B, T, D)``
    - ``Wx``: ``(D, 4H)``、``Wh``: ``(H, 4H)``、``b``: ``(4H,)``
    - 门向量 ``z = x_t Wx + h_{t-1} Wh + b``：``(B, 4H)``，
      四段顺序固定 **[i, f, o, g]**（与 PyTorch ``weight_ih``/``weight_hh`` 的
      ``[i, f, g, o]`` 不同，本模块内部自洽，保存的 ``meta`` 已记录该约定）
    - 返回：``return_sequence=False`` 时返回末步隐状态 ``h_T``: ``(B, H)``；
      ``True`` 时返回全序列 ``(B, T, H)``

    前向递推（逐时间步，``t = 0..T-1``；``h_{-1}=0``、``c_{-1}=0``）::

        z_t = x_t Wx + h_{t-1} Wh + b
        i_t = sigmoid(z_t[:, 0:H  ])          输入门
        f_t = sigmoid(z_t[:, H:2H ])          遗忘门
        o_t = sigmoid(z_t[:, 2H:3H])          输出门
        g_t = tanh   (z_t[:, 3H:4H])          候选记忆
        c_t = f_t * c_{t-1} + i_t * g_t
        h_t = o_t * tanh(c_t)

    反向（BPTT；记 ``dL/dh_t``、``dL/dc_t`` 为来自**当前时刻输出**与**后一时刻**的梯度之和）::

        dh  = dh_out + dh_next                       (B, H)
        do  = dh * tanh(c_t)                         (B, H)
        dc  = dc_next + dh * o_t * (1 - tanh(c_t)^2) (B, H)
        df  = dc * c_{t-1}
        di  = dc * g_t
        dg  = dc * i_t
        dz  = concat[ di*i(1-i), df*f(1-f), do*o(1-o), dg*(1-g^2) ]   (B, 4H)
        dWx += x_t^T dz ; dWh += h_{t-1}^T dz ; db += sum_b dz
        dh_prev = dz Wh^T ; dc_prev = dc * f_t
        dx_t = dz Wx^T

    初始化：``Wx/Wh ~ U(-1/sqrt(H), 1/sqrt(H))``（PyTorch 默认），``b = 0``。
    偏置置零使得初始 ``f = sigmoid(0) = 0.5``，与文献常用做法一致。
    """

    def __init__(self, d_in: int, hidden: int, rng: Optional[np.random.Generator] = None,
                 name: str = "lstm") -> None:
        rng = np.random.default_rng(0) if rng is None else rng
        self.hidden = int(hidden)
        self.name = name
        bound = 1.0 / float(np.sqrt(self.hidden))
        self.Wx = rng.uniform(-bound, bound, size=(d_in, 4 * self.hidden))
        self.Wh = rng.uniform(-bound, bound, size=(self.hidden, 4 * self.hidden))
        self.b = np.zeros(4 * self.hidden)
        self.dWx = np.zeros_like(self.Wx)
        self.dWh = np.zeros_like(self.Wh)
        self.db = np.zeros_like(self.b)
        # 缓存（前向）
        self._xs: Optional[np.ndarray] = None
        self._hs: Optional[np.ndarray] = None      # h_0..h_{T-1}
        self._cs: Optional[np.ndarray] = None      # c_0..c_{T-1}
        self._i = self._f = self._o = self._g = None
        self._ctanh = None

    # -- 前向 ---------------------------------------------------------------
    def forward(self, x: np.ndarray, training: bool = False,
                return_sequence: bool = False):
        """x: ``(B, T, D)`` -> ``(B, H)``（默认）或 ``(B, T, H)``."""
        x = np.asarray(x, dtype=float)
        if x.ndim != 3:
            raise ValueError(f"LSTM 需要 (B, T, D) 三维输入，收到 {x.shape}")
        b, t, _d = x.shape
        h = self.hidden
        h_prev = np.zeros((b, h))
        c_prev = np.zeros((b, h))
        hs = np.zeros((b, t, h))
        cs = np.zeros((b, t, h))
        i_s = np.zeros((b, t, h))
        f_s = np.zeros((b, t, h))
        o_s = np.zeros((b, t, h))
        g_s = np.zeros((b, t, h))
        ct_s = np.zeros((b, t, h))
        for step in range(t):
            z = x[:, step, :] @ self.Wx + h_prev @ self.Wh + self.b    # (B, 4H)
            i = sigmoid(z[:, 0 * h:1 * h])
            f = sigmoid(z[:, 1 * h:2 * h])
            o = sigmoid(z[:, 2 * h:3 * h])
            g = tanh(z[:, 3 * h:4 * h])
            c = f * c_prev + i * g
            ct = tanh(c)
            h_new = o * ct
            i_s[:, step], f_s[:, step], o_s[:, step], g_s[:, step] = i, f, o, g
            cs[:, step], ct_s[:, step] = c, ct
            hs[:, step] = h_new
            h_prev, c_prev = h_new, c
        self._xs = x
        self._hs = hs
        self._cs = cs
        self._i, self._f, self._o, self._g = i_s, f_s, o_s, g_s
        self._ctanh = ct_s
        return hs if return_sequence else hs[:, -1, :]

    # -- 反向 ---------------------------------------------------------------
    def backward(self, dy, return_sequence: bool = False) -> np.ndarray:
        """``dy``: ``(B, H)``（默认）或 ``(B, T, H)``；返回 ``dx``: ``(B, T, D)``."""
        b, t, _d = self._xs.shape
        h = self.hidden
        dy = np.asarray(dy, dtype=float)
        dhs_out = np.zeros((b, t, h))
        if return_sequence and dy.ndim == 3:
            dhs_out += dy
        else:
            dhs_out[:, -1, :] += dy.reshape(b, h)

        dx = np.zeros_like(self._xs)
        self.dWx = np.zeros_like(self.Wx)
        self.dWh = np.zeros_like(self.Wh)
        self.db = np.zeros_like(self.b)
        dh_next = np.zeros((b, h))
        dc_next = np.zeros((b, h))
        for step in range(t - 1, -1, -1):
            i, f, o, g = (self._i[:, step], self._f[:, step],
                          self._o[:, step], self._g[:, step])
            c = self._cs[:, step]
            ct = self._ctanh[:, step]
            c_prev = self._cs[:, step - 1] if step > 0 else np.zeros((b, h))
            h_prev = self._hs[:, step - 1] if step > 0 else np.zeros((b, h))

            dh = dhs_out[:, step] + dh_next
            do = dh * ct
            dc = dc_next + dh * o * (1.0 - ct * ct)
            df = dc * c_prev
            di = dc * g
            dg = dc * i
            dz = np.concatenate([di * i * (1.0 - i),
                                 df * f * (1.0 - f),
                                 do * o * (1.0 - o),
                                 dg * (1.0 - g * g)], axis=1)          # (B, 4H)
            self.dWx += self._xs[:, step, :].T @ dz
            self.dWh += h_prev.T @ dz
            self.db += np.sum(dz, axis=0)
            dx[:, step, :] = dz @ self.Wx.T
            dh_next = dz @ self.Wh.T
            dc_next = dc * f
        return dx

    def params(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.Wx", self.Wx), (f"{self.name}.Wh", self.Wh),
                (f"{self.name}.b", self.b)]

    def grads(self) -> List[Tuple[str, np.ndarray]]:
        return [(f"{self.name}.Wx", self.dWx), (f"{self.name}.Wh", self.dWh),
                (f"{self.name}.b", self.db)]

    named_grads = grads          # 与 ModelBase 的命名梯度接口一致（见 Dense.grads）


class Dropout:
    """Inverted Dropout（Srivastava et al., JMLR 2014；Gal & Ghahramani ICML 2016[5]）.

    训练时按概率 ``p`` 丢弃并**放大 1/(1-p)**，使推理时可**直接关闭**而不改变期望::

        训练: mask ~ Bernoulli(1-p);  y = x * mask / (1-p)
        推理: y = x                （training=False，确定性）

    ``training`` 显式作为 ``forward`` 参数传入，层内部不持有全局模式；
    随机数由层自带的 ``np.random.Generator`` 产生（``seed`` 固定 -> 可复现）。
    """

    def __init__(self, p: float = 0.0, seed: int = 0) -> None:
        if not 0.0 <= p < 1.0:
            raise ValueError(f"dropout 概率必须在 [0,1) 内，收到 {p}")
        self.p = float(p)
        self.rng = np.random.default_rng(seed)
        self._mask: Optional[np.ndarray] = None

    def forward(self, x: np.ndarray, training: bool = True) -> np.ndarray:
        """x: 形状任意（本模块中为 ``(B, H)``）；推理时原样返回."""
        x = np.asarray(x)
        if not training or self.p <= 0.0:
            self._mask = None
            return x
        keep = 1.0 - self.p
        mask = (self.rng.random(x.shape) < keep)
        self._mask = mask / keep
        return x * self._mask

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy 与 forward 输出同形状；推理时（无 mask）恒等回传."""
        if self._mask is None:
            return dy
        return dy * self._mask


# ===========================================================================
# 3. 损失函数
# ===========================================================================
def mse_loss(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """均方误差 ``MSE = (1/N) sum (y - y_hat)^2``（RUL 训练的默认损失）.

    依据 notes-B[2] §1.1b 与"快速结论"表：1D-CNN 与 LSTM 两个基线的损失都是 **MSE**；
    实测结论（N-CMAPSS_DL 损失函数对比）也是 **MSE 最优**（RMSE 6.38 / Score 0.71，
    优于 Huber 7.93/1.13、MSLE 7.51/0.88、NASAScore 7.82/1.05）。
    NASA Score 因含指数放大项、会被少量高估离群点主导，**只作评估**[4]。

    ``N`` 为**样本数**（``y_true`` 的第一维），若 ``y_hat`` 有多列则对列也取平均
    （分位数头 3 列时即为逐列 MSE 的平均）。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    d = y_pred - y_true
    return float(np.mean(d ** 2))


def mse_loss_backward(y_true: np.ndarray, y_pred: np.ndarray) -> np.ndarray:
    """``dL/dy_hat = 2 (y_hat - y) / N``，``N = prod(y_hat.shape)``（与 mse_loss 严格对应）."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return 2.0 * (y_pred - y_true) / float(y_pred.size)


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray,
                 quantiles: Sequence[float] = (0.1, 0.5, 0.9)) -> float:
    """分位数回归的 pinball（quantile）损失（Koenker & Bassett 1978[7]）.

    形状：``y_true`` 为 ``(B,)`` 或 ``(B, 1)``（**同一真值对所有分位数**）；
    ``y_pred`` 为 ``(B, K)``，``K = len(quantiles)``（本模块 K=3，tau=0.1/0.5/0.9）::

        u      = y_true - y_pred                     (B, K)  广播
        rho_tau(u) = max(tau*u, (tau-1)*u) = u*(tau - 1{u<0})
        L      = (1/(B*K)) * sum_{i,k} rho_{tau_k}(u_ik)

    性质（测试中用直接计算验证）：对固定 ``tau``，``rho_tau`` 在 ``u = 0``
    （即 ``y_hat = y``）处取**全局最小**，次梯度为
    ``tau - 1{u<0}``，故最小化该损失等价于让预测逼近 tau 分位数。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.ndim == 1:
        y_true = y_true[:, None]
    tau = np.asarray(quantiles, dtype=float).reshape(1, -1)
    u = y_true - y_pred
    rho = np.maximum(tau * u, (tau - 1.0) * u)
    return float(np.mean(rho))


def pinball_loss_backward(y_true: np.ndarray, y_pred: np.ndarray,
                          quantiles: Sequence[float] = (0.1, 0.5, 0.9)) -> np.ndarray:
    """``dL/dy_hat = -(tau - 1{u<0}) / (B*K)``（u = y_true - y_pred）."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.ndim == 1:
        y_true = y_true[:, None]
    tau = np.asarray(quantiles, dtype=float).reshape(1, -1)
    u = y_true - y_pred
    sub = tau - (u < 0).astype(float)               # d rho / d u
    return -sub / float(y_pred.size)


def monotonicity_penalty(y_pred: np.ndarray, weight: float = 0.0) -> float:
    """分位数交叉(crossing)的**软惩罚**，可选加在 pinball 损失之后.

    取相邻分位数的负间隔之和（仅在交叉时非零）::

        pen = (weight / B) * sum_b sum_k max(0, yhat_{b,k} - yhat_{b,k+1})

    说明：本模块**不**把输出参数化成硬单调形式（例如 ``q1 = mu``、
    ``q2 = mu + softplus(a)``、``q3 = mu + softplus(a) + softplus(b)``），
    因为那会把 Jacobian 变成耦合形式，虽然仍可做数值梯度校验，但会让
    ``head='quantile'`` 的输出不再是"参数直出"。这里选择**输出直出 + 推理期排序 +
    训练期软惩罚**的组合：``weight=0`` 时该项完全不影响梯度，便于逐参数数值校验。

    实现注意（踩过的坑）：前向用 ``sum_b`` 而不是 ``mean_b``，与反向的
    ``weight/B`` 严格对应；若前向误用 ``mean``（即除以 ``B``），反向又乘一次
    ``1/B``，梯度就会**恰好差 B 倍**，数值梯度校验能立刻发现。
    """
    if weight <= 0.0:
        return 0.0
    y_pred = np.asarray(y_pred, dtype=float)
    gap = y_pred[:, :-1] - y_pred[:, 1:]
    return float(weight * np.sum(np.maximum(gap, 0.0)) / y_pred.shape[0])


def monotonicity_penalty_backward(y_pred: np.ndarray, weight: float = 0.0) -> np.ndarray:
    """``monotonicity_penalty`` 对 ``y_pred`` 的梯度，形状与 ``y_pred`` 相同.

    与 :func:`monotonicity_penalty` 严格对应：``d/dyhat_{b,k} = weight/B``，
    ``d/dyhat_{b,k+1} = -weight/B``（仅在 ``gap_k > 0`` 时）。
    """
    y_pred = np.asarray(y_pred, dtype=float)
    g = np.zeros_like(y_pred)
    if weight <= 0.0:
        return g
    b, k = y_pred.shape
    pos = (y_pred[:, :-1] - y_pred[:, 1:]) > 0
    scale = weight / float(b)
    for j in range(k - 1):
        g[pos[:, j], j] += scale
        g[pos[:, j], j + 1] -= scale
    return g


# ===========================================================================
# 4. 优化器
# ===========================================================================
class Adam:
    """Adam 优化器（Kingma & Ba, ICLR 2015[9]）+ 全局范数梯度裁剪[10].

    默认 ``lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8``（论文推荐值）；
    ``clip_value`` 非空时按**全局 L2 范数**裁剪（见 :func:`clip_global_norm`）。

    状态（每个被优化数组一份，按**数组身份** ``id()`` 索引，避免名字冲突）::

        m <- beta1*m + (1-beta1)*g
        v <- beta2*v + (1-beta2)*g^2
        m_hat = m/(1-beta1^t) ; v_hat = v/(1-beta2^t)
        theta <- theta - lr * m_hat / (sqrt(v_hat) + eps)
    """

    def __init__(self, lr: float = 1e-3, beta1: float = 0.9, beta2: float = 0.999,
                 eps: float = 1e-8, clip_value: Optional[float] = 5.0) -> None:
        self.lr = float(lr)
        self.beta1 = float(beta1)
        self.beta2 = float(beta2)
        self.eps = float(eps)
        self.clip_value = clip_value
        self.t = 0
        self._m: Dict[int, np.ndarray] = {}
        self._v: Dict[int, np.ndarray] = {}
        self.last_grad_norm = 0.0

    def step(self, arrays: Sequence[np.ndarray], grads: Sequence[np.ndarray]) -> float:
        """更新一步；``arrays`` 与 ``grads`` 必须一一对应且形状相同。返回裁剪前全局梯度范数."""
        if len(arrays) != len(grads):
            raise ValueError("arrays 与 grads 数量不一致")
        glist = [np.asarray(g, dtype=float) for g in grads]
        norm = clip_global_norm(glist, self.clip_value)
        self.last_grad_norm = norm
        self.t += 1
        bc1 = 1.0 - self.beta1 ** self.t
        bc2 = 1.0 - self.beta2 ** self.t
        for arr, g in zip(arrays, glist):
            key = id(arr)
            if key not in self._m:
                self._m[key] = np.zeros_like(arr)
                self._v[key] = np.zeros_like(arr)
            m, v = self._m[key], self._v[key]
            m *= self.beta1
            m += (1.0 - self.beta1) * g
            v *= self.beta2
            v += (1.0 - self.beta2) * (g * g)
            arr -= self.lr * (m / bc1) / (np.sqrt(v / bc2) + self.eps)
        return norm


# ===========================================================================
# 5. 模型基类
# ===========================================================================
class ModelBase:
    """所有 numpy 模型的统一接口（风格与 ``wiener.py`` 的 dataclass 模型一致）.

    子类必须实现 ``forward`` / ``backward`` / ``params`` / ``set_params``，
    并给出 ``config()``（结构超参，供 ``save``/``load`` 与 PyTorch 重建使用）。

    接口约定
    --------
    - ``forward(x, training=False) -> y``：前向，``x`` 形状由具体模型定义
    - ``backward(dy) -> dx``：接收损失对输出的梯度，逐层链式回传，返回损失对输入的梯度
    - ``params() -> list[(name, array)]``：参数名到**数组引用**（可原地更新）
    - ``set_params(dict|list)``：按名字写入参数
    - ``save(path)`` / ``load(path)``：``np.savez`` 存 ``.npz``；``meta`` 为 JSON 字符串
    """

    name: str = "model"
    head: str = "regression"          # 'regression' | 'quantile'
    quantiles: Tuple[float, ...] = (0.1, 0.5, 0.9)
    norm: Dict[str, object] = {}      # 归一化统计量与额外元信息（写入 meta）

    # -- 子类实现 -----------------------------------------------------------
    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def backward(self, dy: np.ndarray) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def params(self) -> List[Tuple[str, np.ndarray]]:  # pragma: no cover
        raise NotImplementedError

    def set_params(self, params) -> "ModelBase":  # pragma: no cover
        raise NotImplementedError

    # -- 通用 ---------------------------------------------------------------
    @property
    def n_out(self) -> int:
        """输出维度：回归 1、分位数 ``len(quantiles)``."""
        return 1 if self.head == "regression" else len(self.quantiles)

    def config(self) -> dict:
        """结构超参（JSON 可序列化）——save 写入 meta，load 据此重建模型."""
        return {"name": self.name, "head": self.head,
                "quantiles": list(self.quantiles)}

    def _meta_dict(self) -> dict:
        meta = dict(self.config())
        meta["norm"] = self.norm
        meta["n_out"] = self.n_out
        return meta

    def loss(self, y_true: np.ndarray, y_pred: np.ndarray) -> float:
        """训练损失：``regression`` -> MSE；``quantile`` -> pinball（+软单调惩罚）[7,4].

        ``quantile`` 模式下可选叠加 :func:`monotonicity_penalty`（由
        ``cross_penalty`` 控制，默认 0 = 不加），用于抑制分位数交叉。
        """
        if self.head == "quantile":
            return (pinball_loss(y_true, y_pred, self.quantiles)
                    + monotonicity_penalty(y_pred, float(getattr(self, "cross_penalty", 0.0))))
        return mse_loss(y_true, y_pred)

    def loss_backward(self, y_true: np.ndarray, y_pred: np.ndarray) -> np.ndarray:
        """损失对 ``y_pred`` 的梯度，形状与 ``y_pred`` 相同."""
        if self.head == "quantile":
            w = float(getattr(self, "cross_penalty", 0.0))
            return (pinball_loss_backward(y_true, y_pred, self.quantiles)
                    + monotonicity_penalty_backward(y_pred, w))
        return mse_loss_backward(y_true, y_pred)

    def named_grads(self) -> List[Tuple[str, np.ndarray]]:
        """参数梯度（子类提供 ``_grad_pairs``）：``list[(name, array)]``."""
        pairs = getattr(self, "_grad_pairs", None)
        if pairs is None:
            return []
        return pairs()

    def save(self, path) -> Path:
        """保存为 ``.npz``：``p000/p001/...`` 为参数数组，``meta`` 为 JSON 字符串.

        ``meta`` 记录：``name/head/quantiles/n_out``、结构超参（``config()``）
        以及 ``norm``（特征/标签的归一化统计量、窗口长度等），
        便于在 PyTorch 中**按同一超参重建等价网络并迁移参数**。
        """
        p = Path(path)
        if p.suffix != ".npz":
            p = p.with_suffix(".npz")
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {f"p{i:03d}": np.asarray(arr) for i, (_n, arr) in enumerate(self.params())}
        payload["meta"] = np.asarray(json.dumps(self._meta_dict(), ensure_ascii=False))
        np.savez_compressed(p, **payload)
        return p

    @classmethod
    def load(cls, path) -> "ModelBase":
        """从 ``.npz`` 读回：先用 meta 重建结构，再逐参数写入（数值**逐位一致**）."""
        p = Path(path)
        if p.suffix != ".npz":
            p = p.with_suffix(".npz")
        with np.load(p, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            keys = sorted(k for k in z.files if k.startswith("p") and k[1:].isdigit())
            arrays = [np.array(z[k]) for k in keys]
        model = cls.from_config(meta)
        pairs = model.params()
        if len(arrays) != len(pairs):
            raise ValueError(f"参数个数不匹配：文件 {len(arrays)} vs 模型 {len(pairs)}")
        model.set_params({name: arr for (name, _old), arr in zip(pairs, arrays)})
        model.norm = dict(meta.get("norm", {}))
        return model

    @classmethod
    def from_config(cls, meta: dict) -> "ModelBase":  # pragma: no cover
        raise NotImplementedError


# ===========================================================================
# 6. CNN / LSTM / CNN-LSTM 模型
# ===========================================================================
#: 分位数交叉的软惩罚权重（默认 0 = 不启用；>0 时叠加到 pinball 损失上）。
#: 训练时可通过 ``model.cross_penalty = 0.5`` 打开，用于在**训练期**主动抑制
#: 分位数交叉；推理期仍以 ``predict`` 的排序作为最终保证。
_DEFAULT_CROSS_PENALTY = 0.0


class _SeqModelBase(ModelBase):
    """序列模型公共实现（``(B, T, F)`` 输入、按名字取参数、逐层链式反向）.

    子类需提供：
    - ``self._layers``: ``list[(名字, 层对象)]``，顺序即前向顺序（本模块内部不使用
      通用 Sequential 容器，而是显式写 forward/backward，以便注释每个张量形状）
    - ``self._param_layers``: 参与参数更新的层列表
    - ``self._grad_pairs()``: 返回 ``list[(name, grad_array)]``
    """

    def _register(self, layers_with_names):
        self._layers = list(layers_with_names)
        self._param_layers = [ly for _n, ly in self._layers
                              if hasattr(ly, "params") and hasattr(ly, "grads")]
    def params(self) -> List[Tuple[str, np.ndarray]]:
        out: List[Tuple[str, np.ndarray]] = []
        for ly in self._param_layers:
            out.extend(ly.params())
        return out

    def set_params(self, params) -> "_SeqModelBase":
        """``params`` 可为 ``dict{name: array}`` 或 ``list[(name, array)]``."""
        items = list(params.items()) if isinstance(params, dict) else list(params)
        table = dict(self.params())
        for name, arr in items:
            if name not in table:
                raise KeyError(f"未知参数名 {name}（现有：{sorted(table)[:4]} ...）")
            target = table[name]
            if tuple(np.shape(arr)) != tuple(target.shape):
                raise ValueError(f"参数 {name} 形状不匹配：{np.shape(arr)} vs {target.shape}")
            target[...] = arr
        return self

    def _grad_pairs(self) -> List[Tuple[str, np.ndarray]]:
        out: List[Tuple[str, np.ndarray]] = []
        for ly in self._param_layers:
            out.extend(ly.grads())
        return out

    def n_params(self) -> int:
        """可训练参数总量（论文表格/复杂度对比用）."""
        return int(sum(arr.size for _n, arr in self.params()))


class CNNOnly(_SeqModelBase):
    """消融变体 A：**纯 1D-CNN**（去掉 LSTM 分支）.

    结构：``(B, T, F)`` -> 转置 ``(B, F, T)`` -> Conv1d(F→32,k=3)+ReLU
    -> Conv1d(32→64,k=3)+ReLU -> 全局平均池化 -> ``(B, 64)``
    -> Dense(64→64)+ReLU+Dropout(0.3) -> Dense(64→1 或 3)。
    对应 notes-B[2] §1.1b 的 1D-CNN 消融（通道 14→32→64、kernel=3、Dropout(0.3)、MSE），
    结构风格源自 notes-B[1] Li, Ding & Sun (2018) 的 1D-CNN 主干。
    """

    def __init__(self, in_ch: int = 14, T: int = 30, conv_ch: Sequence[int] = (32, 64),
                 hidden: int = 64, head: str = "regression",
                 quantiles: Sequence[float] = (0.1, 0.5, 0.9), dropout: float = 0.3,
                 seed: int = 0, cross_penalty: float = _DEFAULT_CROSS_PENALTY) -> None:
        self.name = "CNNOnly"
        self.in_ch, self.T = int(in_ch), int(T)
        self.conv_ch = tuple(int(c) for c in conv_ch)
        self.hidden = int(hidden)
        self.head = str(head)
        self.quantiles = tuple(float(q) for q in quantiles)
        self.cross_penalty = float(cross_penalty)
        self.norm: Dict[str, object] = {}
        rng = np.random.default_rng(seed)
        c1, c2 = self.conv_ch
        self.conv1 = Conv1d(self.in_ch, c1, 3, rng, "conv1")
        self.conv2 = Conv1d(c1, c2, 3, rng, "conv2")
        self.pool = GlobalAvgPool1d()
        self.fc1 = Dense(c2, hidden, rng, "fc1")
        self.relu1, self.relu2, self.relu3 = ReLU(), ReLU(), ReLU()
        self.drop = Dropout(dropout, seed=seed + 101)
        self.fc2 = Dense(hidden, self.n_out, rng, "fc2")
        self._register([("conv1", self.conv1), ("conv2", self.conv2),
                        ("fc1", self.fc1), ("fc2", self.fc2)])

    def config(self) -> dict:
        d = super().config()
        d.update({"in_ch": self.in_ch, "T": self.T, "conv_ch": list(self.conv_ch),
                  "hidden": self.hidden, "dropout": self.drop.p,
                  "cross_penalty": self.cross_penalty})
        return d

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, T, F)`` -> y: ``(B, 1)`` 或 ``(B, 3)``."""
        x = np.asarray(x, dtype=float)
        h = np.ascontiguousarray(np.transpose(x, (0, 2, 1)))     # (B, F, T)
        h = self.relu1.forward(self.conv1.forward(h, training), training)   # (B, c1, T-2)
        h = self.relu2.forward(self.conv2.forward(h, training), training)   # (B, c2, T-4)
        h = self.pool.forward(h, training)                       # (B, c2)
        h = self.relu3.forward(self.fc1.forward(h, training), training)     # (B, H)
        h = self.drop.forward(h, training)                       # (B, H)
        return self.fc2.forward(h, training)                     # (B, n_out)

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, n_out)`` -> dx: ``(B, T, F)``."""
        g = self.fc2.backward(dy)
        g = self.drop.backward(g)
        g = self.relu3.backward(g)
        g = self.fc1.backward(g)
        g = self.pool.backward(g)
        g = self.relu2.backward(g)
        g = self.conv2.backward(g)
        g = self.relu1.backward(g)
        g = self.conv1.backward(g)                                # (B, F, T)
        return np.ascontiguousarray(np.transpose(g, (0, 2, 1)))   # (B, T, F)

    @classmethod
    def from_config(cls, meta: dict) -> "CNNOnly":
        return cls(in_ch=meta["in_ch"], T=meta["T"], conv_ch=meta["conv_ch"],
                   hidden=meta["hidden"], head=meta["head"],
                   quantiles=meta["quantiles"], dropout=float(meta.get("dropout", 0.3)),
                   cross_penalty=float(meta.get("cross_penalty", 0.0)))


class LSTMOnly(_SeqModelBase):
    """消融变体 B：**纯 LSTM**（去掉 CNN 分支）.

    结构：``(B, T, F)`` -> LSTM(F→hidden=32) -> 取末步 ``h_T`` ``(B, 32)``
    -> Dense(32→64)+ReLU+Dropout(0.3) -> Dense(64→n_out)。
    对应 notes-B[2] 中 LSTM 消融设置（**单层 LSTM，隐藏维 32，取最后时间步 h_T，MSE**），
    以及 notes-B[3] Zheng et al. 2017 的 deep-LSTM 基线风格。
    """

    def __init__(self, in_ch: int = 14, T: int = 30, hidden: int = 32,
                 fc_hidden: int = 64, head: str = "regression",
                 quantiles: Sequence[float] = (0.1, 0.5, 0.9), dropout: float = 0.3,
                 seed: int = 0, cross_penalty: float = _DEFAULT_CROSS_PENALTY) -> None:
        self.name = "LSTMOnly"
        self.in_ch, self.T = int(in_ch), int(T)
        self.hidden, self.fc_hidden = int(hidden), int(fc_hidden)
        self.head = str(head)
        self.quantiles = tuple(float(q) for q in quantiles)
        self.cross_penalty = float(cross_penalty)
        self.norm: Dict[str, object] = {}
        rng = np.random.default_rng(seed)
        self.lstm = LSTM(self.in_ch, self.hidden, rng, "lstm")
        self.fc1 = Dense(self.hidden, self.fc_hidden, rng, "fc1")
        self.relu1 = ReLU()
        self.drop = Dropout(dropout, seed=seed + 202)
        self.fc2 = Dense(self.fc_hidden, self.n_out, rng, "fc2")
        self._register([("lstm", self.lstm), ("fc1", self.fc1), ("fc2", self.fc2)])

    def config(self) -> dict:
        d = super().config()
        d.update({"in_ch": self.in_ch, "T": self.T, "hidden": self.hidden,
                  "fc_hidden": self.fc_hidden, "dropout": self.drop.p,
                  "cross_penalty": self.cross_penalty})
        return d

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, T, F)`` -> y: ``(B, n_out)``."""
        h = self.lstm.forward(np.asarray(x, dtype=float), training)   # (B, H) = h_T
        h = self.relu1.forward(self.fc1.forward(h, training), training)  # (B, fc_hidden)
        h = self.drop.forward(h, training)
        return self.fc2.forward(h, training)                          # (B, n_out)

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, n_out)`` -> dx: ``(B, T, F)``."""
        g = self.fc2.backward(dy)
        g = self.drop.backward(g)
        g = self.relu1.backward(g)
        g = self.fc1.backward(g)
        return self.lstm.backward(g)                                  # (B, T, F)

    @classmethod
    def from_config(cls, meta: dict) -> "LSTMOnly":
        return cls(in_ch=meta["in_ch"], T=meta["T"], hidden=meta["hidden"],
                   fc_hidden=meta.get("fc_hidden", 64), head=meta["head"],
                   quantiles=meta["quantiles"], dropout=float(meta.get("dropout", 0.3)),
                   cross_penalty=float(meta.get("cross_penalty", 0.0)))


class CNNLSTM(_SeqModelBase):
    """**主模型**：CNN 分支（全局平均池化）+ LSTM 分支（末步 h_T）并联 + 回归/分位数头.

    结构（详见模块 docstring 的 ASCII 图）::

        x (B, T, F)
          ├─ 转置 -> (B, F, T)
          │    Conv1d(F→32, k=3) -> ReLU        (B, 32, T-2)
          │    Conv1d(32→64, k=3) -> ReLU       (B, 64, T-4)
          │    GlobalAvgPool1d(时间轴)           (B, 64)
          └─ LSTM(F→hidden=32, 取 h_T)           (B, 32)
        concat -> (B, 64+32=96)
          Dense(96→64) -> ReLU -> Dropout(0.3)   (B, 64)
          Dense(64→n_out)                        (B, n_out)

    其中 ``head='regression'`` 时 ``n_out=1``（损失 MSE）；
    ``head='quantile'`` 时 ``n_out=3``，对应 ``tau = 0.1 / 0.5 / 0.9``（损失 pinball）。

    为什么 CNN 分支用**全局平均池化**而不是 flatten：notes-B §1.1b 的 CNN 用
    ``Flatten -> Linear(64×30 -> 128)``，其参数量随窗口长度线性增长（64×30×128≈24.6 万），
    在本项目"小样本 + 离线 CPU"的场景下过拟合且慢；全局平均池化（Lin et al., ICLR 2014
    "Network in Network" 的 GAP 思想）把参数量降到与 T 无关，同时保留
    notes-B[2] §1.1b "4 层更深 CNN 反而更差"的结论方向（样本量小时**正则化优于加深**）。

    初始化：三层子网络共用 ``np.random.default_rng(seed)`` 顺序取数，
    因此同一 ``seed`` 完全可复现（Deep Ensembles[6] 要求"仅随机初始化不同"，
    通过改变 ``seed`` 即可构造集成成员）。
    """

    def __init__(self, in_ch: int = 14, T: int = 30, conv_ch: Sequence[int] = (32, 64),
                 lstm_hidden: int = 32, hidden: int = 64, head: str = "regression",
                 quantiles: Sequence[float] = (0.1, 0.5, 0.9), dropout: float = 0.3,
                 seed: int = 0, cross_penalty: float = _DEFAULT_CROSS_PENALTY) -> None:
        self.name = "CNNLSTM"
        self.in_ch, self.T = int(in_ch), int(T)
        self.conv_ch = tuple(int(c) for c in conv_ch)
        self.lstm_hidden = int(lstm_hidden)
        self.hidden = int(hidden)
        self.head = str(head)
        self.quantiles = tuple(float(q) for q in quantiles)
        self.cross_penalty = float(cross_penalty)
        self.norm: Dict[str, object] = {}
        rng = np.random.default_rng(seed)
        c1, c2 = self.conv_ch
        # --- CNN 分支 ---
        self.conv1 = Conv1d(self.in_ch, c1, 3, rng, "conv1")
        self.relu1 = ReLU()
        self.conv2 = Conv1d(c1, c2, 3, rng, "conv2")
        self.relu2 = ReLU()
        self.pool = GlobalAvgPool1d()
        # --- LSTM 分支 ---
        self.lstm = LSTM(self.in_ch, self.lstm_hidden, rng, "lstm")
        # --- 融合头 ---
        self.fc1 = Dense(c2 + self.lstm_hidden, hidden, rng, "fc1")
        self.relu3 = ReLU()
        self.drop = Dropout(dropout, seed=seed + 303)
        self.fc2 = Dense(hidden, self.n_out, rng, "fc2")
        self._register([("conv1", self.conv1), ("conv2", self.conv2),
                        ("lstm", self.lstm), ("fc1", self.fc1), ("fc2", self.fc2)])

    def config(self) -> dict:
        d = super().config()
        d.update({"in_ch": self.in_ch, "T": self.T, "conv_ch": list(self.conv_ch),
                  "lstm_hidden": self.lstm_hidden, "hidden": self.hidden,
                  "dropout": self.drop.p, "cross_penalty": self.cross_penalty})
        return d

    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        """x: ``(B, T, F)`` -> y: ``(B, 1)``（回归）或 ``(B, 3)``（分位数）."""
        x = np.asarray(x, dtype=float)
        xc = np.ascontiguousarray(np.transpose(x, (0, 2, 1)))        # (B, F, T)
        hc = self.relu1.forward(self.conv1.forward(xc, training), training)   # (B, 32, T-2)
        hc = self.relu2.forward(self.conv2.forward(hc, training), training)   # (B, 64, T-4)
        hc = self.pool.forward(hc, training)                          # (B, 64)
        hl = self.lstm.forward(x, training)                           # (B, 32) = h_T
        h = np.concatenate([hc, hl], axis=1)                          # (B, 96)
        h = self.relu3.forward(self.fc1.forward(h, training), training)       # (B, 64)
        h = self.drop.forward(h, training)
        return self.fc2.forward(h, training)                          # (B, n_out)

    def backward(self, dy: np.ndarray) -> np.ndarray:
        """dy: ``(B, n_out)`` -> dx: ``(B, T, F)``（两条分支梯度相加）."""
        dy = np.asarray(dy, dtype=float)
        g = self.fc2.backward(dy)
        g = self.drop.backward(g)
        g = self.relu3.backward(g)
        g = self.fc1.backward(g)                                      # (B, 96)
        gc, gl = g[:, :self.conv_ch[1]], g[:, self.conv_ch[1]:]        # (B,64), (B,32)
        # --- LSTM 分支反向：直接对输入序列求梯度 ---
        dx_lstm = self.lstm.backward(gl)                              # (B, T, F)
        # --- CNN 分支反向 ---
        gc = self.pool.backward(gc)                                   # (B, 64, T-4)
        gc = self.relu2.backward(gc)
        gc = self.conv2.backward(gc)                                  # (B, 32, T-2)
        gc = self.relu1.backward(gc)
        gc = self.conv1.backward(gc)                                  # (B, F, T)
        dx_cnn = np.ascontiguousarray(np.transpose(gc, (0, 2, 1)))    # (B, T, F)
        return dx_cnn + dx_lstm

    @classmethod
    def from_config(cls, meta: dict) -> "CNNLSTM":
        return cls(in_ch=meta["in_ch"], T=meta["T"], conv_ch=meta["conv_ch"],
                   lstm_hidden=meta["lstm_hidden"], hidden=meta["hidden"],
                   head=meta["head"], quantiles=meta["quantiles"],
                   dropout=float(meta.get("dropout", 0.3)),
                   cross_penalty=float(meta.get("cross_penalty", 0.0)))


def build_model(kind: str = "cnnlstm", **kw) -> ModelBase:
    """模型工厂：``kind in {'cnnlstm','cnn','lstm'}``（论文消融实验用同一套调用）."""
    table = {"cnnlstm": CNNLSTM, "cnn": CNNOnly, "lstm": LSTMOnly}
    key = str(kind).lower()
    if key not in table:
        raise KeyError(f"未知模型类型 {kind}，可选 {sorted(table)}")
    return table[key](**kw)


# ===========================================================================
# 7. 训练器 / 预测器
# ===========================================================================
def _rmse(a: np.ndarray, b: np.ndarray) -> float:
    """RMSE（内部用；正式评估请用 :func:`phm.metrics.rmse`）[4][8]."""
    return float(np.sqrt(np.mean((np.asarray(a, float) - np.asarray(b, float)) ** 2)))


def fit(model: ModelBase, X_train, y_train, X_val=None, y_val=None,
        epochs: int = 30, batch_size: int = 32, lr: float = 1e-3,
        clip_value: Optional[float] = 5.0, seed: int = 0, verbose: bool = False,
        shuffle: bool = True, y_mean: Optional[float] = None,
        y_std: Optional[float] = None) -> dict:
    """mini-batch Adam 训练循环（按 epoch shuffle，返回逐轮 train/val 损失与 RMSE）.

    参数
    ----
    - ``X_train``: ``(N, T, F)``；``y_train``: ``(N,)`` 或 ``(N, 1)``
    - ``X_val`` / ``y_val``: 可选验证集（同形状）；``None`` 时 history 的 val_* 为 ``None``
    - ``epochs``/``batch_size``/``lr``/``clip_value``/``seed``/``verbose``：见 ``Adam``[9]
    - ``y_mean``/``y_std``：**可选**的标签标准化。为 ``None``（默认）时**不做标签缩放**，
      训练 RMSE 与标签同量纲（RUL 单位=周期），便于与"预测训练集均值"的朴素基线直接比较；
      若提供，则内部把标签变换为 ``(y - y_mean)/y_std`` 训练，并把统计量记录到
      ``model.norm``（保存进 meta）以便推理时反变换。
    - ``shuffle``：每个 epoch 前是否打乱索引（Deep Ensembles[6] 的差异来源之一）

    返回
    ----
    ``history = {"train_loss": [...], "val_loss": [...], "train_rmse": [...],
    "val_rmse": [...], "grad_norm": [...], "best_val_rmse": float,
    "best_epoch": int, "n_params": int}``（损失为**标签原量纲**上的 MSE）
    """
    X_train = np.asarray(X_train, dtype=float)
    y_train = np.asarray(y_train, dtype=float)
    if y_train.ndim == 1:
        y_train = y_train[:, None]
    if len(X_train) != len(y_train):
        raise ValueError("X_train 与 y_train 样本数不一致")
    has_val = X_val is not None and y_val is not None
    if has_val:
        X_val = np.asarray(X_val, dtype=float)
        y_val = np.asarray(y_val, dtype=float)
        if y_val.ndim == 1:
            y_val = y_val[:, None]

    scale = 1.0
    offset = 0.0
    if y_mean is not None and y_std is not None and float(y_std) != 0.0:
        offset, scale = float(y_mean), float(y_std)
    ytr_scaled = (y_train - offset) / scale
    yva_scaled = (y_val - offset) / scale if has_val else None
    model.norm = dict(model.norm or {})
    model.norm.update({"y_mean": offset, "y_std": scale, "T": int(X_train.shape[1]),
                       "F": int(X_train.shape[2]), "n_train": int(len(X_train))})

    opt = Adam(lr=lr, clip_value=clip_value)
    rng = np.random.default_rng(seed)
    n = len(X_train)
    hist: Dict[str, list] = {"train_loss": [], "val_loss": [], "train_rmse": [],
                             "val_rmse": [], "grad_norm": []}
    best_val, best_epoch = float("inf"), -1

    def _loss_and_rmse(xb, yb_scaled, training: bool):
        """返回 (模型损失, 中位数列的均方误差)；两者都在**标签缩放后**的量纲上."""
        yp = np.asarray(model.forward(xb, training=training), dtype=float)
        med = yp[:, 1] if (model.head == "quantile" and yp.shape[1] > 1) else yp[:, 0]
        return float(model.loss(yb_scaled, yp)), float(np.mean((med - yb_scaled[:, 0]) ** 2))

    for ep in range(1, int(epochs) + 1):
        order = rng.permutation(n) if shuffle else np.arange(n)
        ep_loss, ep_mse, ep_gnorm, nb = 0.0, 0.0, 0.0, 0
        for s in range(0, n, int(batch_size)):
            idx = order[s:s + int(batch_size)]
            xb, yb = X_train[idx], ytr_scaled[idx]
            yp = model.forward(xb, training=True)
            dyp = model.loss_backward(yb, yp)
            model.backward(dyp)
            arrays = [a for _nm, a in model.params()]
            grads = [g for _nm, g in model.named_grads()]
            gnorm = opt.step(arrays, grads)
            # 模型损失（回归=MSE，分位数=pinball）按样本数加权累加
            ep_loss += float(model.loss(yb, yp)) * len(idx)
            # RMSE 一律用**中位数预测**（回归头即唯一输出），便于与基线比较
            med = yp[:, 1] if (model.head == "quantile" and yp.shape[1] > 1) else yp[:, 0]
            ep_mse += float(np.mean((med - yb[:, 0]) ** 2)) * len(idx)
            ep_gnorm += gnorm
            nb += 1
        tr_loss = ep_loss / n * (scale ** 2)        # 换算回标签原量纲
        tr_rmse = float(np.sqrt(ep_mse / n)) * scale
        if has_val:
            v_loss, v_mse = _loss_and_rmse(X_val, yva_scaled, training=False)
            v_loss = v_loss * (scale ** 2)
            v_rmse = float(np.sqrt(v_mse)) * scale
            if v_rmse < best_val:
                best_val, best_epoch = v_rmse, ep
        else:
            v_loss, v_rmse = None, None
        hist["train_loss"].append(tr_loss)
        hist["train_rmse"].append(tr_rmse)
        hist["val_loss"].append(v_loss)
        hist["val_rmse"].append(v_rmse)
        hist["grad_norm"].append(ep_gnorm / max(nb, 1))
        if verbose and (ep == 1 or ep % max(1, int(epochs) // 10) == 0 or ep == int(epochs)):
            msg = f"[fit] epoch {ep:4d}/{epochs}  train_loss={tr_loss:.6g}  train_rmse={tr_rmse:.4f}"
            if has_val:
                msg += f"  val_loss={v_loss:.6g}  val_rmse={v_rmse:.4f}"
            msg += f"  |g|={hist['grad_norm'][-1]:.3e}"
            print(msg)
    hist["best_val_rmse"] = best_val if has_val else None
    hist["best_epoch"] = best_epoch
    hist["n_params"] = int(sum(a.size for _n, a in model.params()))
    hist["y_mean"], hist["y_std"] = offset, scale
    return hist


def predict(model: ModelBase, X) -> Tuple[np.ndarray, ...]:
    """推理（``training=False``，Dropout 关闭[5]）.

    - ``head='regression'``：返回 ``(y_hat,)``，``y_hat`` 形状 ``(B,)``
    - ``head='quantile'``：返回 ``(median, lower, upper)``，三者形状均为 ``(B,)``，
      由 ``tau = 0.1 / 0.5 / 0.9`` 三列给出，并在**样本内排序**以保证
      ``lower <= median <= upper`` 对**所有样本**成立（抑制分位数交叉）。

    **标签反标准化**：若 ``model.norm`` 中存在 ``fit(y_mean=..., y_std=...)`` 写入的
    ``y_mean``/``y_std`` 且 ``y_std != 0``，则输出会先做 ``y = y_out * y_std + y_mean``
    再返回（分位数是**线性变换下的等变统计量**，故对三列分别反变换仍然正确）。
    默认 ``fit`` 不启用标签缩放（``y_mean=y_std=None`` -> ``y_std=1, y_mean=0``），
    此时该步骤是恒等变换。

    与 ``phm.metrics`` 的配合：``picp(y_true, lower, upper)`` 给覆盖率、
    ``mpiw(lower, upper)`` 给区间宽度（notes-B §6.2(4)(5)）。
    """
    X = np.asarray(X, dtype=float)
    if X.ndim == 2:
        X = X[None, ...]
    out = np.asarray(model.forward(X, training=False), dtype=float)
    norm = getattr(model, "norm", None) or {}
    scale = float(norm.get("y_std", 1.0) or 1.0)
    offset = float(norm.get("y_mean", 0.0) or 0.0)
    if scale != 1.0 or offset != 0.0:
        out = out * scale + offset                     # 标签反标准化（线性，分位数等变）
    if model.head == "quantile":
        ordered = np.sort(out, axis=1)          # (B, 3) -> 列内升序，消除 crossing
        lower, median, upper = ordered[:, 0], ordered[:, 1], ordered[:, 2]
        return median, lower, upper
    return (out[:, 0],)


def evaluate(model: ModelBase, X, y_true, verbose: bool = False) -> dict:
    """统一评估：RMSE/MAE/NASA Score（+ 分位数模式的 PICP/MPIW）.

    注意（notes-B §0/§6.2）：**训练损失用 MSE，NASA Score 只作评估**——
    Score 对"高估 RUL"的惩罚是指数级的，少数离群点即可主导总分，
    因此本函数把两者**成对返回**。
    """
    from phm import metrics as M

    y_true = np.asarray(y_true, dtype=float).reshape(-1)
    res = predict(model, X)
    if model.head == "quantile":
        median, lower, upper = res
        out = M.evaluate_rul(y_true, median, lower, upper)
    else:
        out = M.evaluate_rul(y_true, res[0])
    if verbose:
        print("[evaluate]", {k: (round(v, 4) if isinstance(v, float) else v)
                             for k, v in out.items()})
    return out


def set_dropout_seeds(model: ModelBase, seed: int) -> None:
    """重置模型中所有 Dropout 层的随机数发生器（测试/复现实验用）."""
    for _n, ly in getattr(model, "_layers", []):
        if isinstance(ly, Dropout):
            ly.rng = np.random.default_rng(seed)
