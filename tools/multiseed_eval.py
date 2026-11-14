# -*- coding: utf-8 -*-
"""多 seed 评测驱动（评审 R-02）.

用法（在仓库根目录）::

    python tools/multiseed_eval.py --dataset synthetic --seeds 0,1,2,3,4 \
        --model mean,wiener --epochs 1 --out artifacts/multiseed

每个 seed 调用一次 ``python -m phm.train``，然后聚合为
``artifacts/multiseed/multiseed.json``，并打印均值±std 与配对 bootstrap 表。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALGO = ROOT / "algo"
if str(ALGO) not in sys.path:
    sys.path.insert(0, str(ALGO))

from phm.significance import aggregate_runs, format_table  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="多 seed 评测 + 配对 bootstrap 显著性")
    ap.add_argument("--dataset", default="synthetic", choices=["synthetic", "cmapss"])
    ap.add_argument("--data-dir", default=None, help="cmapss 数据目录")
    ap.add_argument("--subset", default="FD001")
    ap.add_argument("--seeds", default="0,1,2,3,4")
    ap.add_argument("--model", default="mean,wiener")
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--clip", type=float, default=None)
    ap.add_argument("--cal-ratio", type=float, default=None)
    ap.add_argument("--n-train", type=int, default=None, help="仅 synthetic 生效")
    ap.add_argument("--n-test", type=int, default=None, help="仅 synthetic 生效")
    ap.add_argument("--out", default="artifacts/multiseed")
    ap.add_argument("--n-boot", type=int, default=2000)
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    if len(seeds) < 5:
        print(f"[warn] 只有 {len(seeds)} 个 seed，评审要求 >=5；结论只能作为初步结果。")

    outdir = (ROOT / args.out) if not pathlib.Path(args.out).is_absolute() else pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    run_dirs = []
    for seed in seeds:
        run_out = outdir / f"seed-{seed}"
        cmd = [sys.executable, "-m", "phm.train", "--dataset", args.dataset,
               "--subset", args.subset, "--model", args.model,
               "--epochs", str(args.epochs), "--window", str(args.window),
               "--seed", str(seed), "--out", str(run_out)]
        if args.data_dir:
            cmd += ["--data-dir", args.data_dir]
        if args.clip is not None:
            cmd += ["--clip", str(args.clip)]
        if args.cal_ratio is not None:
            cmd += ["--cal-ratio", str(args.cal_ratio)]
        if args.n_train is not None:
            cmd += ["--n-train", str(args.n_train)]
        if args.n_test is not None:
            cmd += ["--n-test", str(args.n_test)]
        print(f"[seed {seed}] " + " ".join(cmd[1:]))
        subprocess.run(cmd, cwd=str(ALGO), check=True)
        run_dirs.append(run_out)

    agg = aggregate_runs(run_dirs, n_boot=args.n_boot)
    (outdir / "multiseed.json").write_text(
        json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    print(format_table(agg))
    print(f"\n[输出] {outdir / 'multiseed.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
