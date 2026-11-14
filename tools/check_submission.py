"""提交包自检：确认 DOCX 与 ZIP 完整、且不含缓存/备份/隔离环境残留.

用法（在 phm-system 目录下）::

    <python> tools/check_submission.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
EXPECT_IN_ZIP = [
    # 包根的一键入口（必须是可双击的 .cmd，且位于根目录）
    "启动演示看板.cmd", "集成到yudao仓库.cmd", "运行全部自检.cmd", "构建yudao模块.cmd",
    "导师请看这里.md", "汇报文档", "README.md", "CHANGELOG.md",
    "docs/01-算法设计与公式.md", "docs/02-文献综述与选型依据.md", "docs/03-数据集与评测协议.md",
    "docs/04-yudao集成与部署指南.md", "docs/05-API契约.md", "docs/08-引用核验记录.md",
    "docs/09-当前待办与分工.md", "docs/10-不足与改进.md", "docs/11-优化清单.md",
    "docs/12-设备参数清单与采集SOP.md", "docs/13-进一步发展建议.md",
    "research/notes-A-hi-and-statistical.md", "research/notes-C-chinese-practice.md",
    "algo/phm/serve.py", "algo/phm/models/nn_numpy.py", "algo/tests/test_nn.py",
    "algo/phm/paramspec.py", "algo/phm/degradation.py", "algo/tests/test_degradation.py",
    "algo/requirements.txt",
    "yudao/sql/phm_schema.sql", "yudao/sql/phm_demo_data.sql", "yudao/sql/phm_sensor_seed.sql",
    "tools/integrate_yudao.ps1", "tools/serve.cmd", "tools/contract_check.py",
    "tools/gen_param_artifacts.py", "tools/demo_draw_check.js", "tools/build_yudao.ps1",
    "demo/index.html", "demo/deviation.js",
]

#: 不允许出现在包内文本里的当前环境痕迹（发给导师的包必须是路径无关的）。
#: 注意：这里刻意用字符串拼接而不是字面量，否则本文件自己会命中"路径泄漏"（自指误报）。
LOCAL_MARKERS = ["FTRC" + "CTV", "Desktop" + "\\big new", "Desktop" + "/big new",
                 ".dsh" + "-runtimes", "dsh" + "-runtimes"]
TEXT_EXT = {".md", ".txt", ".cmd", ".ps1", ".py", ".json", ".yml", ".yaml", ".sql", ".ts",
            ".vue", ".java", ".xml", ".bat"}


def main() -> int:
    ok = True
    docxs = sorted(DIST.glob("*.docx"))
    zips = sorted(DIST.glob("*.zip"))
    if not docxs:
        print("[FAIL] dist 下没有 .docx"); ok = False
    if not zips:
        print("[FAIL] dist 下没有 .zip"); ok = False

    if docxs:
        d = docxs[-1]
        print(f"[docx] {d.name}  {d.stat().st_size / 1024:.0f} KB")
        try:
            with zipfile.ZipFile(d) as zf:
                bad = zf.testzip()
                parts = zf.namelist()
            print(f"       内部部件 {len(parts)} 个，完整性 {'OK' if bad is None else '损坏: ' + str(bad)}")
            if bad is not None:
                ok = False
        except Exception as exc:                       # noqa: BLE001
            print(f"       [FAIL] 不是合法 docx: {exc}"); ok = False
        checks = DIST / "_checks.json"
        if checks.exists():
            try:
                data = json.loads(checks.read_text(encoding="utf-8"))
                txt = json.dumps(data, ensure_ascii=False)
                import re
                m = re.search(r'"paragraphs"\s*:\s*(\d+)', txt)
                t = re.search(r'"tables"\s*:\s*(\d+)', txt)
                print(f"       结构校验：paragraphs={m.group(1) if m else '?'} tables={t.group(1) if t else '?'}")
            except Exception as exc:                   # noqa: BLE001
                print(f"       [WARN] _checks.json 解析失败: {exc}")

    if zips:
        z = zips[-1]
        print(f"[zip ] {z.name}  {z.stat().st_size / 1024 / 1024:.2f} MB")
        with zipfile.ZipFile(z) as zf:
            names = zf.namelist()
            bad = zf.testzip()
        print(f"       条目 {len(names)} 个，完整性 {'OK' if bad is None else '损坏: ' + str(bad)}")
        if bad is not None:
            ok = False
        for key in EXPECT_IN_ZIP:
            if not any(key in n for n in names):
                print(f"       [FAIL] 缺少 {key}"); ok = False
        dirty = [n for n in names if ("__pycache__" in n) or (".bak-" in n) or ("_unittest_" in n)
                 or n.endswith((".pyc", ".log", ".err", ".tmp"))
                 or n.startswith("artifacts/") or "/artifacts/" in n or n.startswith("logs/")]
        if dirty:
            print(f"       [FAIL] 含 {len(dirty)} 个应排除文件，例如 {dirty[:3]}"); ok = False

        # 必须是扁平结构：解压后一键脚本就在根目录，不出现顶层包裹目录
        wrapped = [n for n in names if n.startswith("PHM-项目提交包")]
        if wrapped:
            print(f"       [FAIL] 存在顶层包裹目录（解压会双层嵌套），例如 {wrapped[:2]}"); ok = False
        roots = {n.split("/")[0] for n in names}
        for cmd in ("启动演示看板.cmd", "集成到yudao仓库.cmd", "运行全部自检.cmd"):
            if cmd not in roots:
                print(f"       [FAIL] 包根缺少一键入口 {cmd}"); ok = False
        print("       根目录条目:", ", ".join(sorted(roots))[:150])

        # 当前环境路径泄漏检查（发给导师的包必须路径无关）
        leaked = []
        with zipfile.ZipFile(z) as zf:
            for n in names:
                if pathlib.PurePosixPath(n).suffix.lower() not in TEXT_EXT:
                    continue
                try:
                    text = zf.read(n).decode("utf-8", errors="ignore")
                except Exception:                          # noqa: BLE001
                    continue
                for marker in LOCAL_MARKERS:
                    if marker in text:
                        leaked.append(f"{n} ({marker})")
                        break
        if leaked:
            print(f"       [FAIL] {len(leaked)} 个文件含当前环境绝对路径，例如:")
            for item in leaked[:6]:
                print(f"              {item}")
            ok = False
        else:
            print("       路径泄漏检查: OK（未发现当前环境绝对路径）")

        # .cmd/.bat 必须是纯 ASCII：cmd.exe 按 OEM 代码页（中文 Windows 为 GBK）解析，
        # 文件里任何非 ASCII 字节（包括 REM 注释与 findstr 的中文模式）都会被拆成非法命令，
        # 导致脚本静默失效——本项目连续踩过两次，因此在这里加硬性回归检查。
        non_ascii = []
        with zipfile.ZipFile(z) as zf:
            for n in names:
                if pathlib.PurePosixPath(n).suffix.lower() not in (".cmd", ".bat"):
                    continue
                raw = zf.read(n)
                bad = [(i, b) for i, b in enumerate(raw) if b > 127]
                if bad:
                    non_ascii.append(f"{n} (首个非 ASCII 字节位置 {bad[0][0]})")
        if non_ascii:
            print(f"       [FAIL] {len(non_ascii)} 个批处理文件含非 ASCII 字符（会导致 cmd 解析失败）:")
            for item in non_ascii:
                print(f"              {item}")
            ok = False
        else:
            print("       批处理 ASCII 检查: OK（所有 .cmd 均为纯 ASCII）")

        tops = sorted({n.split("/")[1] for n in names if len(n.split("/")) > 1})
        print("       子目录:", ", ".join(tops))

    print("结论:", "提交包可用" if ok else "存在问题，请修复后再提交")
    print("[RESULT]", "PASS" if ok else "FAIL")   # ASCII 标记，供 .cmd 批处理判断
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
