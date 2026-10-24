# -*- coding: utf-8 -*-
"""探查 NASA Milling 的 mill.mat 结构（v2，struct_as_record=True）。

已知：mill.mat 是 MATLAB 5.0，顶层变量 mill = 1x167 struct 数组（167 次走刀）。
本脚本列出每个 cut 的字段、各通道长度、VB 的分布与所在位置，
并统计 case 数与每个 case 的 cut 数。
"""
from __future__ import annotations

import sys
import numpy as np
import scipy.io as sio

MAT = r"C:\Users\Tsing-Chihaoyee\Desktop\Hoi_Chihao_i\软件所实习\RUL Prognosis\datasets\milling\mill\mill.mat"


def flat(x):
    return np.asarray(x).squeeze()


def main() -> None:
    mat = sio.loadmat(MAT, squeeze_me=True, struct_as_record=True)
    mill = mat["mill"]
    n = mill.shape[0] if mill.ndim else 1
    mill = np.atleast_1d(mill)
    print("=" * 72)
    print(f"cut 总数: {mill.size}")
    print(f"每项字段: {mill[0].dtype.names}")
    print("=" * 72)

    # 逐 cut 汇总
    cases = []
    rows = []
    for i in range(mill.size):
        c = mill[i]
        rec = {}
        for f in c.dtype.names:
            rec[f] = c[f]
        case = int(flat(rec["case"])) if "case" in rec else -1
        run = int(flat(rec["run"])) if "run" in rec else -1
        time = float(flat(rec["time"])) if "time" in rec else np.nan
        vb = float(flat(rec["VB"])) if "VB" in rec else np.nan
        doc = float(flat(rec["DOC"])) if "DOC" in rec else np.nan
        feed = float(flat(rec["feed"])) if "feed" in rec else np.nan
        material = str(flat(rec["material"])) if "material" in rec else ""
        lens = {}
        for ch in ("smcAC", "smcDC", "vib_table", "vib_spindle", "AE_table", "AE_spindle"):
            if ch in rec:
                lens[ch] = int(flat(rec[ch]).size)
        cases.append(case)
        rows.append((i, case, run, time, vb, doc, feed, material, lens))

    cases_arr = np.array(cases)
    uniq = sorted(set(cases))
    print(f"\ncase 数: {len(uniq)}   范围 {min(uniq)}..{max(uniq)}")
    print("每 case 的 cut 数:")
    for c in uniq:
        cnt = int((cases_arr == c).sum())
        print(f"  case {c:2d}: {cnt:3d} cuts")

    print("\n前 8 个 cut 的字段值:")
    print(f"{'idx':>3} {'case':>4} {'run':>3} {'time':>7} {'VB':>7} {'DOC':>5} {'feed':>5} {'material':>10}  ch_lens")
    for r in rows[:8]:
        print(f"{r[0]:>3} {r[1]:>4} {r[2]:>3} {r[3]:>7.1f} {r[4]:>7.3f} {r[5]:>5.2f} {r[6]:>5.2f} {r[7]:>10}  {r[8]}")

    vbs = np.array([r[4] for r in rows])
    print(f"\nVB 统计: n={np.isfinite(vbs).sum()}  "
          f"min={np.nanmin(vbs):.3f}  max={np.nanmax(vbs):.3f}  "
          f"中位={np.nanmedian(vbs):.3f}")
    print(f"VB 缺失数: {int((~np.isfinite(vbs)).sum())} / {len(vbs)}")

    print("\n各通道长度分布:")
    for ch in ("smcAC", "smcDC", "vib_table", "vib_spindle", "AE_table", "AE_spindle"):
        vals = [r[8].get(ch) for r in rows if ch in r[8]]
        if vals:
            a = np.array(vals)
            print(f"  {ch:12s} n={a.size:3d}  min={a.min()}  max={a.max()}  中位={int(np.median(a))}")

    print("\n每个 case 的 VB 序列（看是否 run-to-failure）:")
    for c in uniq:
        idx = [r for r in rows if r[1] == c]
        seq = [r[4] for r in idx]
        finite = [f"{v:.2f}" for v in seq if np.isfinite(v)]
        print(f"  case {c:2d}: cuts={len(idx):2d}  VB=[{', '.join(finite[:20])}{' ...' if len(finite) > 20 else ''}]")


if __name__ == "__main__":
    sys.exit(main())
