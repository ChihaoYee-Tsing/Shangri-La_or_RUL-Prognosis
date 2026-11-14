# -*- coding: utf-8 -*-
"""C-MAPSS 数据目录校验 / 合成测试数据生成器.

用法（在仓库根目录执行，Python 需带 numpy）::

    # 1) 校验真实数据目录（文件存在、能解析、单元数与 RUL 行数一致）
    python tools/check_cmapss.py --data-dir algo/datasets/CMAPSS --subset FD001

    # 2) 没有真实数据时：生成 C-MAPSS 官方格式的合成数据，先跑通流程
    python tools/check_cmapss.py --make-synthetic algo/datasets/_synthetic_cmapss --subset FD001

    # 3) 生成并立即校验
    python tools/check_cmapss.py --make-synthetic algo/datasets/_synthetic_cmapss --check
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALGO = ROOT / "algo"
if str(ALGO) not in sys.path:
    sys.path.insert(0, str(ALGO))


def files_for(data_dir: pathlib.Path, subset: str) -> list[pathlib.Path]:
    return [data_dir / f"train_{subset}.txt", data_dir / f"test_{subset}.txt",
            data_dir / f"RUL_{subset}.txt"]


def make_synthetic(outdir: pathlib.Path, subset: str, n_train: int, n_test: int, seed: int) -> None:
    from phm.simulate import cmapss_like, write_cmapss
    ds = cmapss_like(n_train=n_train, n_test=n_test, seed=seed)
    paths = write_cmapss(outdir, ds, subset=subset)
    print(f"[ok] 已生成合成 C-MAPSS（{subset}）：")
    for name, p in paths.items():
        print(f"     {name}: {p}  ({p.stat().st_size / 1024:.1f} KB)")
    print("     注意：这是仿真数据，只用于流程/回归测试，不能当真实基准结论。")


def check(data_dir: pathlib.Path, subset: str) -> int:
    missing = [p for p in files_for(data_dir, subset) if not p.exists()]
    if missing:
        print("[FAIL] 缺少文件：")
        for p in missing:
            print(f"       {p}")
        print("       官方数据文件命名必须为 train_FD001.txt / test_FD001.txt / RUL_FD001.txt（区分大小写）。")
        print("       下载：https://data.nasa.gov/docs/legacy/CMAPSSData.zip")
        print("       镜像：https://zenodo.org/records/15346912/files/CMAPSSData.zip?download=1")
        return 1

    from phm.dataio import load_cmapss
    try:
        ds = load_cmapss(data_dir, subset=subset)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 解析失败：{exc}")
        print("       常见原因：文件不是空格分隔的 26 列；或 RUL 文件行数与测试单元数不一致。")
        return 1

    rows = sum(X.shape[0] for _u, _T, X in ds.train_units)
    trows = sum(X.shape[0] for _u, _T, X in ds.test_units)
    print(f"[ok] {subset} 解析成功")
    print(f"     训练单元 {len(ds.train_units)} 个 / {rows} 行；测试单元 {len(ds.test_units)} 个 / {trows} 行")
    cols = ds.train_units[0][2].shape[1] if ds.train_units else 0
    print(f"     矩阵列数 {cols}（= 3 工况 + {ds.n_sensors} 传感器）；RUL 标签 {ds.test_rul.size} 个")
    print(f"     RUL 范围：min={ds.test_rul.min():.0f}  max={ds.test_rul.max():.0f}  "
          f"mean={ds.test_rul.mean():.1f}")
    print(f"     路径：{data_dir.resolve()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="C-MAPSS 数据目录校验 / 合成数据生成")
    ap.add_argument("--data-dir", default="algo/datasets/CMAPSS", help="含 train_/test_/RUL_ 文件的目录")
    ap.add_argument("--subset", default="FD001", choices=["FD001", "FD002", "FD003", "FD004"])
    ap.add_argument("--make-synthetic", default=None, metavar="DIR",
                    help="不校验，改为在 DIR 生成 C-MAPSS 官方格式的合成数据")
    ap.add_argument("--check", action="store_true", help="生成后立即校验")
    ap.add_argument("--n-train", type=int, default=20)
    ap.add_argument("--n-test", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    if args.make_synthetic:
        outdir = (ROOT / args.make_synthetic) if not pathlib.Path(args.make_synthetic).is_absolute() \
            else pathlib.Path(args.make_synthetic)
        make_synthetic(outdir, args.subset, args.n_train, args.n_test, args.seed)
        if args.check:
            print()
            return check(outdir, args.subset)
        return 0
    data_dir = (ROOT / args.data_dir) if not pathlib.Path(args.data_dir).is_absolute() \
        else pathlib.Path(args.data_dir)
    return check(data_dir, args.subset)


if __name__ == "__main__":
    raise SystemExit(main())
