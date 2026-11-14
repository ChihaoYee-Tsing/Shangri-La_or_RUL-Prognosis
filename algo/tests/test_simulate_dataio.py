"""仿真数据生成与数据读写的严格验证（C-MAPSS 兼容格式往返、无信息泄漏）.

覆盖论文性质与工程约束
----------------------
* Saxena et al. (PHM 2008 Challenge, DOI 10.1109/PHM.2008.4711414)：C-MAPSS 数据文件的
  列布局（``unit cycle op1..3 s1..s21``，空格分隔、无表头）与 RUL 文件语义；
  仿真器必须与该格式完全一致，才能让"仿真数据与真实数据走同一套加载代码"这一
  回归承诺成立。
* Liu et al. (IEEE TASE 2013)：多通道→一维退化量的数据级融合（复合健康指数）。
* **无信息泄漏**：所有融合统计量（均值/标准差/退化方向/归一化尺度）必须只用训练集
  估计，测试集不得参与 —— 否则论文精度虚高。

运行::

    cd phm-system/algo && python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import csv
import math
import shutil
import unittest
import uuid
from pathlib import Path

import numpy as np

from phm.config import ARTIFACT_DIR
from phm.dataio import (compose_degradation, load_cmapss, load_csv_series, load_series_json,
                        save_series_json, to_series)
from phm.simulate import SENSORS, cmapss_like, write_cmapss


def _scratch_dir() -> Path:
    """在工作区内创建一个**可写**的临时目录.

    说明：
    1. 本项目的沙箱只保证工作区可写，``tempfile`` 默认的 ``%TEMP%`` 可能被拒绝，
       因此把临时目录放在 ``phm.config.ARTIFACT_DIR``（工作区内的 artifacts/）之下；
    2. **不能使用 ``tempfile.mkdtemp``**：它内部执行 ``os.mkdir(path, 0o700)``，
       在 Windows 沙箱下该 mode 会被落实成限制性 ACL，导致新目录自身不可写
       （实测：mkdtemp 出来的目录里既不能建文件也不能建子目录）。
       用 ``Path.mkdir()``（默认 mode 0o777）创建则正常。
    """
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    for _ in range(200):
        candidate = ARTIFACT_DIR / f"_unittest_{uuid.uuid4().hex[:10]}"
        try:
            candidate.mkdir(parents=True)
        except FileExistsError:
            continue
        return candidate
    raise RuntimeError("无法创建临时测试目录")


class _ScratchMixin:
    def setUp(self):
        self._tmp = _scratch_dir()
        self.addCleanup(shutil.rmtree, str(self._tmp), True)

    @property
    def tmp(self) -> Path:
        return self._tmp


class TestCmapssLike(_ScratchMixin, unittest.TestCase):
    """仿真 C-MAPSS 数据的形状、有限性与退化敏感性."""

    N_TRAIN, N_TEST, SEED = 40, 5, 11

    @classmethod
    def setUpClass(cls):
        cls.ds = cmapss_like(n_train=cls.N_TRAIN, n_test=cls.N_TEST, seed=cls.SEED)

    def test_shapes_and_counts(self):
        self.assertEqual(len(self.ds.train_units), self.N_TRAIN)
        self.assertEqual(len(self.ds.test_units), self.N_TEST)
        self.assertEqual(self.ds.test_rul.size, self.N_TEST, "test_rul 长度必须与测试单元数一致")
        self.assertEqual(self.ds.n_sensors, 21)
        for uid, life, X in self.ds.train_units + self.ds.test_units:
            self.assertEqual(X.shape, (life, 24), "每行必须为 3 工况 + 21 传感器 = 24 列")
            self.assertGreaterEqual(life, 1)
            self.assertTrue(np.all(np.isfinite(X)), f"单元 {uid} 含 NaN/Inf")
            self.assertTrue(np.all(X[:, 0] > 0.0) and np.all(X[:, 2] > 0.0))

    def test_train_lives_in_configured_range_and_test_rul_positive(self):
        for _uid, life, _X in self.ds.train_units:
            self.assertGreaterEqual(life, 128)
            self.assertLessEqual(life, 362)
        self.assertTrue(np.all(self.ds.test_rul >= 1.0), "测试单元被截断，真实 RUL 必须为正")
        self.assertTrue(np.all(np.isfinite(self.ds.test_rul)))
        # 测试单元行数 = 全长 - RUL
        for (uid, cut, X), rul in zip(self.ds.test_units, self.ds.test_rul):
            self.assertEqual(X.shape[0], cut)
            self.assertGreater(rul, 0.0)
            self.assertGreater(uid, 0)

    def test_sensor_channel_accessor(self):
        uid, _life, X = self.ds.train_units[0]
        col = self.ds.channel(self.ds.train_units[0], "T30")
        np.testing.assert_allclose(col, X[:, 3 + 2], rtol=1e-12)

    def test_sensitive_channels_change_while_constant_channels_do_not(self):
        """退化敏感通道在寿命末期与初期的均值必须显著不同（配对 t 检验，|t|>4）.

        实测（n_train=40, seed=11）：**15/15** 个 ``SENSORS`` 中标记为敏感的通道
        |t| ∈ [27.8, 47.3]，全部满足；6 个近似常数通道 |t| ≤ 2.10，全部不满足。
        要求至少 10 个敏感通道满足（这里断言 15 个中 ≥10，并额外要求敏感通道的
        通过数严格多于非敏感通道）。
        """
        sens_idx = [i for i, s in enumerate(SENSORS) if s[5]]
        const_idx = [i for i, s in enumerate(SENSORS) if not s[5]]
        self.assertEqual(len(sens_idx), 15)
        self.assertEqual(len(const_idx), 6)

        def t_stat(i: int) -> float:
            col = 3 + i
            d = np.asarray([X[-10:, col].mean() - X[:10, col].mean()
                            for _u, _T, X in self.ds.train_units], dtype=float)
            se = float(np.std(d, ddof=1)) / math.sqrt(d.size)
            return abs(float(d.mean()) / se) if se > 0 else 0.0

        sens_pass = [i for i in sens_idx if t_stat(i) > 4.0]
        const_pass = [i for i in const_idx if t_stat(i) > 4.0]
        self.assertGreaterEqual(len(sens_pass), 10,
                                f"仅 {len(sens_pass)}/{len(sens_idx)} 个敏感通道通过显著性检验")
        self.assertEqual(len(sens_pass), len(sens_idx), "实测 15/15 敏感通道均显著")
        self.assertGreater(len(sens_pass), len(const_pass),
                           "敏感通道的通过数必须严格多于近似常数通道")

    def test_degradation_direction_matches_sensor_table(self):
        """末期均值 − 初期均值 的符号必须与 ``SENSORS`` 声明的 Δ 符号一致."""
        ids = [i for i, s in enumerate(SENSORS) if s[5]]
        for i in ids:
            col = 3 + i
            first = float(np.mean([X[:10, col].mean() for _u, _T, X in self.ds.train_units]))
            last = float(np.mean([X[-10:, col].mean() for _u, _T, X in self.ds.train_units]))
            delta = SENSORS[i][3]
            if abs(delta) < 1e-9:
                continue
            self.assertEqual(np.sign(last - first), np.sign(delta),
                             f"传感器 {SENSORS[i][0]} 的退化方向与 SENSORS 表不一致")

    def test_reproducible_with_same_seed(self):
        a = cmapss_like(n_train=3, n_test=2, seed=99)
        b = cmapss_like(n_train=3, n_test=2, seed=99)
        c = cmapss_like(n_train=3, n_test=2, seed=100)
        for (u1, _l1, X1), (u2, _l2, X2) in zip(a.train_units, b.train_units):
            np.testing.assert_array_equal(X1, X2)
        self.assertFalse(np.array_equal(a.train_units[0][2], c.train_units[0][2]),
                         "不同 seed 应产生不同数据")


class TestCmapssRoundTrip(_ScratchMixin, unittest.TestCase):
    """write_cmapss → load_cmapss 往返一致性（仿真数据与真实数据共用加载代码）."""

    @classmethod
    def setUpClass(cls):
        cls.ds = cmapss_like(n_train=6, n_test=3, seed=5)

    def test_roundtrip_counts_rows_and_rul(self):
        write_cmapss(self.tmp, self.ds)
        for name in ("train_FD001.txt", "test_FD001.txt", "RUL_FD001.txt"):
            self.assertTrue((self.tmp / name).is_file(), f"{name} 未写出")
        rt = load_cmapss(self.tmp, subset="FD001")
        self.assertEqual(len(rt.train_units), len(self.ds.train_units))
        self.assertEqual(len(rt.test_units), len(self.ds.test_units))
        # 每单元行数必须一致
        for (u1, t1, X1), (u2, t2, X2) in zip(self.ds.train_units, rt.train_units):
            self.assertEqual(u1, u2)
            self.assertEqual(t1, t2)
            self.assertEqual(X1.shape, X2.shape)
        for (u1, t1, X1), (u2, t2, X2) in zip(self.ds.test_units, rt.test_units):
            self.assertEqual(u1, u2)
            self.assertEqual(t1, t2)
            self.assertEqual(X1.shape, X2.shape)
        np.testing.assert_allclose(rt.test_rul, self.ds.test_rul, rtol=1e-4)

    def test_roundtrip_values(self):
        """数值往返：写入用 ``%.4f``，故绝对量化误差上界为 5e-5（半个末位）.

        因此断言 (a) 逐元素 ``max|ΔX| ≤ 5.1e-5``；(b) 全体 ``rtol=1e-4, atol=1e-4``；
        (c) 对量级 ≥1 的通道（排除 0.03 量级的 farB）严格 ``rtol=1e-4``。
        """
        write_cmapss(self.tmp, self.ds)
        rt = load_cmapss(self.tmp, subset="FD001")
        max_abs = 0.0
        max_rel_big = 0.0
        for (_u, _t, X1), (_u2, _t2, X2) in zip(self.ds.train_units, rt.train_units):
            np.testing.assert_allclose(X2, X1, rtol=1e-4, atol=1e-4)
            max_abs = max(max_abs, float(np.max(np.abs(X1 - X2))))
            big = np.abs(X1) >= 1.0
            if big.any():
                max_rel_big = max(max_rel_big, float(np.max(np.abs(X1[big] - X2[big]) / np.abs(X1[big]))))
        self.assertLessEqual(max_abs, 5.1e-5, f"绝对值化误差 {max_abs:.3e} 超出 %.4f 的量化上界")
        self.assertLess(max_rel_big, 1e-4, f"量级≥1 的通道相对误差 {max_rel_big:.3e} 超过 1e-4")

    def test_file_format_is_nasa_compatible(self):
        """官方格式：空格分隔、无表头、每行 ``unit cycle op1..3 s1..s21`` 共 26 列，RUL 每行一个整数."""
        write_cmapss(self.tmp, self.ds)
        train_lines = (self.tmp / "train_FD001.txt").read_text(encoding="utf-8").strip().split("\n")
        n_rows = sum(t for _u, t, _X in self.ds.train_units)
        self.assertEqual(len(train_lines), n_rows)
        for line in train_lines[:50]:
            parts = line.split(" ")
            self.assertEqual(len(parts), 26, f"行 {line!r} 列数不是 26")
            float(parts[0])
            float(parts[1])
        rul_lines = (self.tmp / "RUL_FD001.txt").read_text(encoding="utf-8").strip().split("\n")
        self.assertEqual(len(rul_lines), len(self.ds.test_units))
        for line, expect in zip(rul_lines, self.ds.test_rul):
            self.assertAlmostEqual(float(line), float(expect), places=6)

    def test_mismatched_rul_length_raises(self):
        write_cmapss(self.tmp, self.ds)
        (self.tmp / "RUL_FD001.txt").write_text("10\n20\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_cmapss(self.tmp, subset="FD001")

    def test_empty_file_raises(self):
        (self.tmp / "train_FD001.txt").write_text("", encoding="utf-8")
        (self.tmp / "test_FD001.txt").write_text("", encoding="utf-8")
        (self.tmp / "RUL_FD001.txt").write_text("1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_cmapss(self.tmp, subset="FD001")


class TestComposeDegradation(unittest.TestCase):
    """多通道→一维退化量融合：归一化、阈值与**无信息泄漏**."""

    @classmethod
    def setUpClass(cls):
        cls.ds = cmapss_like(n_train=20, n_test=4, seed=8)
        cls.train, cls.test, cls.threshold = compose_degradation(cls.ds)

    def test_returns_all_units_with_matching_lengths(self):
        self.assertEqual(set(self.train.keys()), {u for u, _t, _X in self.ds.train_units})
        self.assertEqual(set(self.test.keys()), {u for u, _t, _X in self.ds.test_units})
        for uid, T, _X in self.ds.train_units:
            self.assertEqual(self.train[uid].size, T)
            self.assertTrue(np.all(np.isfinite(self.train[uid])))
            self.assertAlmostEqual(float(self.train[uid][0]), 0.0, places=9, msg="退化量首值归零")
        for uid, T, _X in self.ds.test_units:
            self.assertEqual(self.test[uid].size, T)

    def test_threshold_positive_and_ends_normalised(self):
        self.assertGreater(self.threshold, 0.0)
        ends = np.asarray([v[-1] for v in self.train.values()])
        self.assertAlmostEqual(float(np.mean(ends)), 1.0, delta=0.3,
                               msg="训练单元退化量末值均值应≈1（失效阈值定义）")
        self.assertLess(abs(float(np.mean(ends)) - 1.0), 1e-9,
                        "按训练集尺度归一后末值均值应精确为 1")

    def test_degradation_is_non_decreasing_on_average(self):
        # 各训练单元寿命不等长，无法直接 vstack；改为逐单元比较前/后 10% 区段的均值。
        # 退化量按训练集末值均值归一后，各单元末期相对首期的平均增幅应显著为正。
        gains = []
        for uid in sorted(self.train):
            x = self.train[uid]
            k = max(3, x.size // 10)
            gains.append(float(x[-k:].mean() - x[:k].mean()))
        self.assertGreater(float(np.mean(gains)), 0.5,
                           f"全体训练单元的退化增量均值应明显为正，实测 {np.mean(gains):.3f}")
        self.assertGreater(float(np.min(gains)), 0.0)

    def test_no_information_leakage_from_test_set(self):
        """**关键断言**：只改动测试集（乘 7 倍），训练集退化序列必须逐元素完全不变."""
        ds2 = cmapss_like(n_train=20, n_test=4, seed=8)
        ds2.test_units = [(u, T, X * 7.0) for u, T, X in ds2.test_units]
        train2, test2, th2 = compose_degradation(ds2)
        self.assertAlmostEqual(th2, self.threshold, places=12)
        for uid in self.train:
            np.testing.assert_array_equal(train2[uid], self.train[uid])
        # 测试集本身（经同一尺度变换后）必须随输入改变 → 说明用的是训练集尺度
        changed = any(not np.array_equal(test2[u], self.test[u]) for u in self.test)
        self.assertTrue(changed, "测试集退化量应随测试数据变化")

    def test_train_statistics_scale_the_test_series(self):
        """测试集退化量 = (raw - 首值) / 训练集末值均值：尺度只由训练集决定."""
        ds2 = cmapss_like(n_train=20, n_test=4, seed=8)
        ds2.train_units = [(u, T, X * 3.0) for u, T, X in ds2.train_units]
        train2, test2, _ = compose_degradation(ds2)
        # 训练集放大 3 倍后，其归一化曲线形状不变（尺度被吸收）
        for uid in sorted(self.train)[:5]:
            np.testing.assert_allclose(train2[uid], self.train[uid], atol=1e-9)
        # 而测试集因为用的是被放大的训练尺度，退化量应缩小约 3 倍
        ratio = np.mean([abs(test2[u][-1]) / max(abs(self.test[u][-1]), 1e-12)
                         for u in sorted(self.test)])
        self.assertLess(ratio, 0.5, f"测试集退化量应随训练尺度放大而缩小，实测比值 {ratio:.3f}")

    def test_informative_only_flag_changes_channel_set(self):
        only_inf = compose_degradation(self.ds, informative_only=True)[0]
        all_ch = compose_degradation(self.ds, informative_only=False)[0]
        for uid in only_inf:
            # 全部 21 通道参与时，恒定通道会稀释退化信号 → 末值不同
            self.assertFalse(np.allclose(only_inf[uid], all_ch[uid]))


class TestSeriesIO(_ScratchMixin, unittest.TestCase):
    """统一序列结构 to_series / JSON 往返."""

    def test_to_series_fields(self):
        s = to_series([0, 1, 2], [0.1, 0.2, 0.3],
                      features={"rms": [1.0, 2.0, 3.0]}, event_flags=[0, 1, 0], unit="HOUR")
        self.assertEqual(s["unit"], "HOUR")
        self.assertEqual(s["t"], [0.0, 1.0, 2.0])
        self.assertEqual(s["x"], [0.1, 0.2, 0.3])
        self.assertEqual(s["features"]["rms"], [1.0, 2.0, 3.0])
        self.assertEqual(s["eventFlags"], [0, 1, 0])

    def test_optional_fields_absent(self):
        s = to_series([0, 1], [1.0, 2.0])
        self.assertNotIn("features", s)
        self.assertNotIn("eventFlags", s)
        self.assertEqual(s["unit"], "DAY")

    def test_json_roundtrip_identical(self):
        series = to_series([0.0, 1.0, 2.0, 3.0], [0.0, 0.25, 0.5, 0.75],
                           features={"a": [1.0, 2.0, 3.0, 4.0], "b": [4.0, 3.0, 2.0, 1.0]},
                           event_flags=[0, 0, 1, 0], unit="DAY")
        p = save_series_json(self.tmp / "sub" / "series.json", series)
        self.assertTrue(p.is_file())
        back = load_series_json(p)
        self.assertEqual(back, series)
        self.assertEqual(back["t"], series["t"])
        self.assertEqual(back["features"]["b"], series["features"]["b"])

    def test_json_keeps_chinese_readable(self):
        series = to_series([0], [1.0])
        series["note"] = "中文备注"
        p = save_series_json(self.tmp / "cn.json", series)
        self.assertIn("中文备注", p.read_text(encoding="utf-8"))
        self.assertEqual(load_series_json(p)["note"], "中文备注")


class TestLoadCsvSeries(_ScratchMixin, unittest.TestCase):
    """用户自有 CSV 的读入（列名可配置）."""

    def _write_csv(self) -> Path:
        p = self.tmp / "series.csv"
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t", "x", "rms", "kurt", "flag", "note"])
            rows = [(0, "0.00", "1.5", "3.0", "0", "a"),
                    (1, "0.10", "1.6", "3.1", "0", "b"),
                    (2, "0.25", "1.9", "3.4", "1", "c"),
                    ("", "2.0", "3.6", "0", "d")]      # t 为空的行必须被跳过
            for r in rows:
                w.writerow(r)
        return p

    def test_basic_read(self):
        p = self._write_csv()
        s = load_csv_series(p, feature_cols=["rms", "kurt"])
        self.assertEqual(s["t"], [0.0, 1.0, 2.0], "空 t 行必须跳过")
        self.assertEqual(s["x"], [0.0, 0.1, 0.25])
        self.assertEqual(s["features"]["rms"], [1.5, 1.6, 1.9])
        self.assertEqual(s["features"]["kurt"], [3.0, 3.1, 3.4])
        self.assertEqual(s["unit"], "DAY")

    def test_event_column(self):
        p = self._write_csv()
        s = load_csv_series(p, event_col="flag")
        self.assertEqual(s["eventFlags"], [0, 0, 1])

    def test_custom_column_names_and_unit(self):
        p = self.tmp / "custom.csv"
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["cycle", "wear"])
            w.writerow([10, "0.3"])
            w.writerow([11, "0.4"])
        s = load_csv_series(p, t_col="cycle", x_col="wear", unit="CYCLE")
        self.assertEqual(s["unit"], "CYCLE")
        self.assertEqual(s["t"], [10.0, 11.0])
        self.assertEqual(s["x"], [0.3, 0.4])

    def test_bom_and_missing_x_default_to_zero(self):
        p = self.tmp / "bom.csv"
        p.write_text("\ufefft,x\n0,0.5\n1,\n", encoding="utf-8")
        s = load_csv_series(p)
        self.assertEqual(s["t"], [0.0, 1.0])
        self.assertEqual(s["x"], [0.5, 0.0], "缺失的 x 应按 0 处理（而非抛异常）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
