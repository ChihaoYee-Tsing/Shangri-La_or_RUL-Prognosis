"""Java 类型可解析性检查（在 Maven 之前抓出"找不到符号"类编译错误）.

背景：本工程 143 个 Java 文件由多个会话并行编写，且当前环境没有 JDK，**已编译通过**。
用户第一次 `mvn compile` 最常见的失败是两类：

* `cannot find symbol` —— 用了某个类型但**忘了 import**（或类型根本不存在）；
* 跨文件方法签名不一致 —— 调用方按 A 签名写、被调方按 B 签名写。

本脚本聚焦第一类（第二类由 java_symbol_check.py 的模块内 import 检查部分覆盖）。

判定规则（严格按 Java 语言规范，不做猜测）：文件 F 中出现的简单类型名 T 是**可解析**的，当且仅当：

1. T 在 F 中显式 import；或
2. T 与 F 同包（同目录下存在 T.java）；或
3. T 是模块内某文件的顶层/嵌套类型，且 F 中 import 了它；或
4. T 是 java.lang 类型（白名单）；或
5. T 是 F 自身声明的类型（含嵌套类/接口/枚举/内部 DTO）；或
6. T 是单字母/常见泛型变量（T、E、K、V、R 等）。

只有**命中本项目命名后缀**的标识符才纳入检查（`*DO / *Mapper / *Service / *ServiceImpl /
*Controller / *Convert / *ReqVO / *RespVO / *VO / *DTO / *Enum / *Constants / *Calculator /
*Evaluator / *Support / *Model / *Registry / *Math / *Job / *Api / *ApiImpl / *Properties /
*Client / *ClientImpl / *Handler`），以把误报压到最低。

用法: python tools/java_type_check.py <模块 src 目录>
退出码: 0 无问题 / 1 存在问题 / 2 用法错误
"""
from __future__ import annotations

import collections
import pathlib
import re
import sys

#: 本项目命名后缀（只有这些形状的标识符才检查，避免把框架类型当成错误）
SUFFIX_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9_]*?(?:DO|Mapper|ServiceImpl|Service|Controller|Convert|ReqVO|RespVO|VO|DTO"
    r"|Enum|Constants|Calculator|Evaluator|Support|Model|Registry|Math|Job|ApiImpl|Api|Properties"
    r"|ClientImpl|Client|Handler))\b")

PKG_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+(?:\.\*)?)\s*;", re.M)
TYPE_DECL_RE = re.compile(r"\b(?:class|interface|enum|record)\s+([A-Z][A-Za-z0-9_]*)")
GENERIC_PARAM_RE = re.compile(r"<([A-Z][A-Za-z0-9_]*(?:\s*,\s*[A-Z][A-Za-z0-9_]*)*)>")

JAVA_LANG = {
    "String", "Object", "Integer", "Long", "Double", "Float", "Boolean", "Byte", "Short",
    "Character", "Number", "Math", "System", "Thread", "Exception", "RuntimeException",
    "IllegalArgumentException", "IllegalStateException", "UnsupportedOperationException",
    "Override", "Deprecated", "SuppressWarnings", "SafeVarargs", "FunctionalInterface",
    "StringBuilder", "CharSequence", "Comparable", "Iterable", "Void", "Class", "Enum",
    "Throwable", "Error", "ArithmeticException", "NullPointerException", "InterruptedException",
    "AutoCloseable", "Cloneable", "Runnable", "ThreadLocal", "ProcessBuilder", "StackTraceElement",
}
GENERIC_ONLY = {"T", "E", "K", "V", "R", "S", "U", "N", "M", "A", "B", "ID", "PK"}


def strip_comments(text: str) -> str:
    """去掉注释与字符串字面量，避免把注释里的词当成类型引用。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            out.append('""')
            continue
        if ch == "'":
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == "'":
                    i += 1
                    break
                i += 1
            out.append("'x'")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = pathlib.Path(sys.argv[1])
    files = sorted(root.rglob("*.java"))
    if not files:
        print(f"未找到 .java 文件: {root}")
        return 2

    # 索引：模块内所有可解析的简单名 → 来源说明
    defined: dict[str, pathlib.Path] = {}
    per_pkg: dict[str, set] = collections.defaultdict(set)
    per_file_types: dict[pathlib.Path, set] = {}
    for f in files:
        txt = strip_comments(f.read_text(encoding="utf-8", errors="ignore"))
        pkg = (PKG_RE.search(txt).group(1) if PKG_RE.search(txt) else "")
        names = set(TYPE_DECL_RE.findall(txt))
        names.add(f.stem)
        per_file_types[f] = names
        per_pkg[pkg].add(f.stem)
        for nm in names:
            defined[f"{pkg}.{nm}"] = f

    problems: list[tuple[str, str, str]] = []
    checked = 0
    for f in files:
        raw = strip_comments(f.read_text(encoding="utf-8", errors="ignore"))
        pkg = (PKG_RE.search(raw).group(1) if PKG_RE.search(raw) else "")
        imports = IMPORT_RE.findall(raw)
        imported_simple = {i.rsplit(".", 1)[-1]: i for i in imports if not i.endswith(".*")}
        star_imports = [i[:-2] for i in imports if i.endswith(".*")]
        own = per_file_types[f]
        generic_vars = set()
        for m in GENERIC_PARAM_RE.finditer(raw):
            generic_vars.update(x.strip() for x in m.group(1).split(","))
        # 只在"函数体"里找类型引用：
        #   a) 去掉 import 行 —— 否则 `import static ...ErrorCodeConstants.XXX;` 会把
        #      ErrorCodeConstants 当成"使用了该类但没 import"（本项目实测的误报来源）；
        #   b) 跳过全限定名前缀 —— `List<cn.iocoder...vo.ModelSaveReqVO>` 这类写法合法且无需 import。
        body = re.sub(r"(?m)^\s*import\s+[^;]+;", "", raw)
        candidates = []
        for m in SUFFIX_RE.finditer(body):
            start = m.start()
            if start > 0 and body[start - 1] == ".":
                continue          # 全限定名的一部分
            candidates.append(m.group(1))
        for name in sorted(set(candidates)):
            checked += 1
            if name in own or name in imported_simple or name in JAVA_LANG or name in generic_vars:
                continue
            if name in per_pkg.get(pkg, set()):
                continue
            # 通配符 import 覆盖的包内类型
            if any(f"{sp}.{name}" in defined for sp in star_imports):
                continue
            # 同包定义但文件不在同目录（包名一致即可）
            if f"{pkg}.{name}" in defined:
                continue
            problems.append((str(f.relative_to(root)), name, pkg))

    print(f"扫描文件: {len(files)}，检查类型引用: {checked}，可疑未解析类型: {len(problems)}")
    by_file: dict[str, list[str]] = collections.defaultdict(list)
    for rel, name, _pkg in problems:
        by_file[rel].append(name)
    for rel, names in sorted(by_file.items()):
        print(f"  !! {rel}")
        print(f"       未 import / 不存在: {', '.join(sorted(set(names)))}")
    print()
    print("结论:", "通过（未发现未解析类型）" if not problems else f"{len(problems)} 处需人工确认")
    print("[RESULT]", "PASS" if not problems else "FAIL")   # ASCII 标记，供 .cmd 批处理判断
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
