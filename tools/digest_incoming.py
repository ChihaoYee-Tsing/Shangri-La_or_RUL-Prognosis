"""把外部 zip 的内容整理成一份 UTF-8 摘要文件，供审阅（不执行任何内容）。

用法: python tools/digest_incoming.py "<zip路径>" <输出md路径>
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import zipfile

CODE_LINE = re.compile(rb"^(class|def|async def)\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)


def dump_text(path: pathlib.Path, max_lines: int, max_chars: int = 12000) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:                                  # noqa: BLE001
        return f"（无法读取: {exc}）"
    lines = text.splitlines()
    body = "\n".join(lines[:max_lines])
    if len(lines) > max_lines:
        body += f"\n... （共 {len(lines)} 行，此处只显示前 {max_lines} 行）"
    if len(body) > max_chars:
        body = body[:max_chars] + "\n... （已截断）"
    return body


def main() -> int:
    zip_path = pathlib.Path(sys.argv[1])
    out_md = pathlib.Path(sys.argv[2])
    dest = out_md.parent / "colleague-v1"
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest)

    files = sorted(p for p in dest.rglob("*") if p.is_file())
    rel = lambda p: p.relative_to(dest).as_posix()
    chunks: list[str] = []

    chunks.append(f"# 同事修订版 zip 内容摘要\n\nzip: `{zip_path.name}`（{zip_path.stat().st_size:,} 字节）\n"
                  f"解压到: `{dest}`\n文件数: {len(files)}\n")
    chunks.append("## 1. 目录树\n\n```\n")
    for p in files:
        chunks.append(f"{p.stat().st_size:>9,}  {rel(p)}\n")
    chunks.append("```\n")

    # 小文件全文
    for name in ["README.md", "使用指南.md", "运行指南.md", "README_EN.md"]:
        hit = [p for p in files if p.name == name]
        for p in hit:
            chunks.append(f"\n## 2. `{rel(p)}`（全文）\n\n```markdown\n{dump_text(p, 400)}\n```\n")

    for name in ["requirements.txt"]:
        for p in [x for x in files if x.name == name]:
            chunks.append(f"\n## 3. `{rel(p)}`\n\n```\n{dump_text(p, 100)}\n```\n")

    # 后端与前端
    for name in ["main.py", "app.py", "server.py", "config.js", "main.js", "app.js", "index.html"]:
        for p in [x for x in files if x.name == name]:
            chunks.append(f"\n## 4. `{rel(p)}`\n\n```\n{dump_text(p, 160)}\n```\n")

    # health_index.py：只给结构 + 头部
    for p in [x for x in files if x.name == "health_index.py"]:
        raw = p.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        chunks.append(f"\n## 5. `{rel(p)}` 结构（{len(text.splitlines())} 行）\n\n")
        chunks.append("### 5.1 文件头（前 90 行）\n\n```python\n" + dump_text(p, 90) + "\n```\n")
        chunks.append("\n### 5.2 顶层 class/def 清单\n\n```\n")
        for m in CODE_LINE.finditer(raw):
            kind = m.group(1).decode()
            name = m.group(2).decode()
            line_no = raw[:m.start()].count(b"\n") + 1
            chunks.append(f"L{line_no:<5} {kind:<10} {name}\n")
        chunks.append("```\n")
        # 关键词命中：论文/公式/阈值/参考文献
        for kw in ["参考文献", "DOI", "公式", "熵权", "AHP", "威布尔", "Wiener", "LSTM",
                   "阈值", "TODO", "FIXME", "hardcode", "写死"]:
            n = text.count(kw)
            if n:
                chunks.append(f"- 关键词 `{kw}` 出现 {n} 次\n")

    # 清单类长文档
    for p in files:
        if p.suffix == ".md" and p.name not in ("README.md", "使用指南.md", "运行指南.md"):
            chunks.append(f"\n## 6. `{rel(p)}`（前 80 行 / 共 {len(p.read_text(encoding='utf-8', errors='replace').splitlines())} 行）\n\n"
                          f"```markdown\n{dump_text(p, 80)}\n```\n")

    # 输出物
    for p in files:
        if p.name == "summary.txt":
            chunks.append(f"\n## 7. `{rel(p)}`（全文）\n\n```\n{dump_text(p, 120)}\n```\n")
    for p in files:
        if p.suffix == ".json":
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:                                 # noqa: BLE001
                continue
            chunks.append(f"\n## 8. `{rel(p)}` JSON 结构\n\n```\n")
            def walk(o, prefix="", depth=0):
                if depth > 2:
                    return
                if isinstance(o, dict):
                    for k, v in list(o.items())[:20]:
                        t = type(v).__name__
                        chunks.append(f"{prefix}{k}: {t}"
                                      + (f" (len={len(v)})" if isinstance(v, (list, dict)) else f" = {v!r}"[:80])
                                      + "\n")
                        walk(v, prefix + "  ", depth + 1)
                elif isinstance(o, list) and o:
                    walk(o[0], prefix + "[0].", depth + 1)
            walk(data)
            chunks.append("```\n")

    out_md.write_text("".join(chunks), encoding="utf-8")
    print(f"[ok] 摘要已写入 {out_md}（{out_md.stat().st_size} 字节）")
    print(f"[ok] 解压目录 {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
