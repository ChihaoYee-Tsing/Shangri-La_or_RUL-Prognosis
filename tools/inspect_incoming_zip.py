"""只读分析外部送来的 zip（同事修订版）：清点结构、判定技术栈、扫描风险信号。

不做任何执行：只读取 zip 条目名、大小，并把内容解压到工作区内的 `_incoming/<name>/`
供后续人工/脚本审阅（不运行其中的任何程序）。

用法::

    python tools/inspect_incoming_zip.py "<zip 路径>" [-x 解压目录]

输出：
  * 条目总数、解压后大小、文件类型分布、疑似依赖/构建产物目录
  * 顶层与二层目录树
  * 技术栈判定（Java/Maven、Node、Python、SQL、文档）
  * 风险扫描（硬编码本机路径、明文口令、内网 IP、可执行文件、超大文件）
"""
from __future__ import annotations

import argparse
import collections
import pathlib
import re
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "_incoming"

#: 不该出现在"交付包"里的目录（依赖/构建产物/VCS 缓存）
JUNK_DIRS = {"node_modules", "target", "build", "dist", ".git", ".idea", "venv", ".venv",
             "__pycache__", ".pytest_cache", ".mvn", "logs", "tmp"}
CODE_SUFFIX = {".java": "Java", ".kt": "Kotlin", ".py": "Python", ".ts": "TypeScript",
               ".tsx": "TypeScript", ".js": "JavaScript", ".vue": "Vue", ".go": "Go",
               ".sql": "SQL", ".md": "Markdown", ".xml": "XML", ".yml": "YAML",
               ".yaml": "YAML", ".json": "JSON", ".sh": "Shell", ".cmd": "Batch",
               ".bat": "Batch", ".ps1": "PowerShell"}
RISK_PATTERNS = {
    "本机/用户绝对路径": re.compile(rb"[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9_.\-]+"),
    "明文口令/密钥": re.compile(rb"(?i)(password|passwd|secret|api[_\-]?key|access[_\-]?key)\s*[:=]\s*[\"']?[A-Za-z0-9!@#$%^&*_\-]{6,}"),
    "内网/公网 IP": re.compile(rb"\b(?:\d{1,3}\.){3}\d{1,3}:\d{2,5}\b"),
    "JDBC 明文连接串": re.compile(rb"jdbc:[a-z]+://[^\"'\s]+"),
}
EXEC_SUFFIX = {".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".jar", ".war"}


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} GB"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("-x", "--extract-to", default=None)
    ap.add_argument("-n", "--max-risk-files", type=int, default=400)
    args = ap.parse_args()

    zpath = pathlib.Path(args.zip_path)
    if not zpath.exists():
        print(f"[FAIL] 文件不存在: {zpath}")
        return 2
    if not zipfile.is_zipfile(zpath):
        print(f"[FAIL] 不是合法 zip: {zpath}")
        return 2

    with zipfile.ZipFile(zpath) as zf:
        infos = zf.infolist()
        files = [i for i in infos if not i.is_dir()]
        total = sum(i.file_size for i in files)
        print(f"=== 基本 ===")
        print(f"  zip: {zpath.name}  {human(zpath.stat().st_size)}")
        print(f"  条目: {len(infos)}（文件 {len(files)}，目录 {len(infos) - len(files)}）")
        print(f"  解压后大小: {human(total)}")

        # 顶层 / 二层
        tops: collections.Counter = collections.Counter()
        for i in files:
            parts = pathlib.PurePosixPath(i.filename.replace("\\", "/")).parts
            if parts:
                tops[parts[0]] += 1
        print(f"\n=== 顶层条目（按文件数）===")
        for k, v in tops.most_common(40):
            print(f"  {v:5d}  {k}")

        # 类型分布
        kinds: collections.Counter = collections.Counter()
        for i in files:
            ext = pathlib.PurePosixPath(i.filename.lower()).suffix
            kinds[CODE_SUFFIX.get(ext, ext or "(无扩展名)")] += 1
        print(f"\n=== 文件类型分布 ===")
        for k, v in kinds.most_common(20):
            print(f"  {v:5d}  {k}")

        # 垃圾目录
        junk = collections.Counter()
        for i in files:
            parts = set(pathlib.PurePosixPath(i.filename.replace("\\", "/")).parts)
            for j in parts & JUNK_DIRS:
                junk[j] += 1
        if junk:
            print(f"\n=== 含依赖/构建/缓存目录（交付包通常应剔除）===")
            for k, v in junk.most_common():
                print(f"  {v:5d}  个文件位于 {k}/")

        # 大文件
        big = sorted(files, key=lambda i: -i.file_size)[:8]
        print(f"\n=== 最大的 8 个文件 ===")
        for i in big:
            print(f"  {human(i.file_size):>9}  {i.filename}")

        # 可执行/二进制
        execs = [i.filename for i in files
                 if pathlib.PurePosixPath(i.filename.lower()).suffix in EXEC_SUFFIX]
        print(f"\n=== 可执行/脚本/二进制文件: {len(execs)} 个 ===")
        for n in execs[:15]:
            print(f"  {n}")

        # 技术栈信号
        names = [i.filename.replace("\\", "/") for i in files]
        signals = {
            "Maven 根 pom": [n for n in names if n.count("/") == 1 and n.endswith("pom.xml")][:3],
            "前端 package.json": [n for n in names if n.endswith("package.json")][:5],
            "Python 依赖": [n for n in names if n.endswith(("requirements.txt", "pyproject.toml"))][:5],
            "SQL 脚本": [n for n in names if n.lower().endswith(".sql")][:8],
            "README": [n for n in names if pathlib.PurePosixPath(n.lower()).name.startswith("readme")][:5],
            "Docker": [n for n in names if "dockerfile" in n.lower() or n.endswith("docker-compose.yml")][:5],
        }
        print(f"\n=== 技术栈信号 ===")
        for k, v in signals.items():
            print(f"  {k}: {len(v)} 个" + (f" -> {v}" if v else ""))

        # 风险扫描（只读前 N 个文本文件）
        print(f"\n=== 风险扫描（文本文件，最多 {args.max_risk_files} 个）===")
        hits: dict[str, list[str]] = {k: [] for k in RISK_PATTERNS}
        scanned = 0
        text_ext = {".java", ".py", ".ts", ".js", ".vue", ".yml", ".yaml", ".xml", ".json",
                    ".sql", ".md", ".properties", ".sh", ".cmd", ".bat", ".ps1", ".env",
                    ".txt", ".conf", ".ini"}
        for i in files:
            if scanned >= args.max_risk_files:
                break
            if pathlib.PurePosixPath(i.filename.lower()).suffix not in text_ext:
                continue
            if i.file_size > 2 * 1024 * 1024:
                continue
            try:
                data = zf.read(i)
            except Exception:                                  # noqa: BLE001
                continue
            scanned += 1
            for label, pat in RISK_PATTERNS.items():
                if pat.search(data):
                    hits[label].append(i.filename)
        for label, items in hits.items():
            if items:
                print(f"  [{label}] {len(items)} 个文件，例如:")
                for n in items[:6]:
                    print(f"      {n}")
            else:
                print(f"  [{label}] 未发现")

        # 解压
        if args.extract_to:
            out = pathlib.Path(args.extract_to)
            out.mkdir(parents=True, exist_ok=True)
            zf.extractall(out)
            print(f"\n[已解压] {out}（仅用于静态审阅，未执行任何内容）")
        else:
            out = DEFAULT_OUT / re.sub(r"[^\w\-]+", "_", zpath.stem)
            out.mkdir(parents=True, exist_ok=True)
            zf.extractall(out)
            print(f"\n[已解压] {out}（仅用于静态审阅，未执行任何内容）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
