"""SQL 脚本静态预检（Lead 侧独立验证；无需安装 MySQL）.

四份 SQL 由不同会话并行编写，且**本机没有 MySQL，从未真正执行过**。本脚本做能在静态
层面证明的检查，降低用户首次执行时的失败风险：

1. 语句切分与括号/反引号配平（正确跳过 `--` / `/* */` 注释与字符串字面量）；
2. 每条 `INSERT INTO t (cols) VALUES (...),(...)` 的**列数与每个元组的值个数一致**；
3. `phm_*` 表的每个列名**必须存在于 `phm_schema.sql` 的建表语句中**（防拼错列名）；
4. `system_*` 表名属于 yudao 已知系统表白名单；
5. 已知 JSON 列的字面量必须能被 `json.loads` 解析。

用法::

    python tools/sql_check.py yudao/sql/phm_schema.sql yudao/sql/phm_menu.sql \
        yudao/sql/phm_dict.sql yudao/sql/phm_demo_data.sql
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Dict, List, Optional, Set, Tuple

YUDao_TABLES = {
    "system_menu", "system_role_menu", "system_dict_type", "system_dict_data",
    "system_users", "system_role", "system_dept", "system_tenant",
}
JSON_COLUMNS = {
    "sub_scores", "top_factors", "feature_snapshot", "dim_weights", "level_thresholds",
    "ahp_matrix", "metric_bounds", "params_json", "metrics_json", "percentiles",
    "curve_json", "rated_params", "normal_range", "remark_json", "snapshot",
}


def strip_sql(text: str) -> str:
    """去掉注释，同时保持字符串字面量内的内容不变（长度不保证一致，此处只用于切分）。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "'" or ch == '"':
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                out.append(text[i])
                if text[i] == "\\" and i + 1 < n:
                    out.append(text[i + 1]); i += 2; continue
                if text[i] == quote:
                    if i + 1 < n and text[i + 1] == quote:      # 转义的双写引号
                        out.append(text[i + 1]); i += 2; continue
                    i += 1
                    break
                i += 1
            continue
        if ch == "-" and text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == "/" and text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def split_statements(text: str) -> List[str]:
    stmts, buf, depth = [], [], 0
    quote: Optional[str] = None
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(text[i + 1]); i += 2; continue
            if ch == quote:
                if i + 1 < n and text[i + 1] == quote:
                    buf.append(text[i + 1]); i += 2; continue
                quote = None
            i += 1
            continue
        if ch in "'\"":
            quote = ch; buf.append(ch); i += 1; continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            stmts.append("".join(buf).strip()); buf = []; i += 1; continue
        buf.append(ch); i += 1
    if "".join(buf).strip():
        stmts.append("".join(buf).strip())
    return stmts


def parse_schema_columns(text: str) -> Dict[str, Set[str]]:
    """从建表脚本解析 {表名: {列名}}."""
    tables: Dict[str, Set[str]] = {}
    for m in re.finditer(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?\s*\((.*?)\n\)\s*ENGINE",
                         text, re.S | re.I):
        name, body = m.group(1), m.group(2)
        cols = set()
        for line in body.split("\n"):
            line = line.strip()
            cm = re.match(r"`(\w+)`\s+[A-Za-z]", line)
            if cm:
                cols.add(cm.group(1))
        tables[name] = cols
    return tables


def split_top_level(inner: str) -> List[str]:
    """按顶层逗号切分（跳过括号与字符串内的逗号）。"""
    parts, buf, depth = [], [], 0
    quote: Optional[str] = None
    i, n = 0, len(inner)
    while i < n:
        ch = inner[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(inner[i + 1]); i += 2; continue
            if ch == quote:
                if i + 1 < n and inner[i + 1] == quote:
                    buf.append(inner[i + 1]); i += 2; continue
                quote = None
            i += 1
            continue
        if ch in "'\"":
            quote = ch; buf.append(ch); i += 1; continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf).strip()); buf = []; i += 1; continue
        buf.append(ch); i += 1
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def extract_tuples(values_part: str) -> List[str]:
    """从 VALUES 之后的部分提取所有顶层 (...) 元组。"""
    tuples, depth, start, quote = [], 0, None, None
    i, n = 0, len(values_part)
    while i < n:
        ch = values_part[i]
        if quote:
            if ch == "\\":
                i += 2; continue
            if ch == quote:
                quote = None
            i += 1; continue
        if ch in "'\"":
            quote = ch
        elif ch == "(":
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and start is not None:
                tuples.append(values_part[start:i])
                start = None
        i += 1
    return tuples


def check_json_literals(cols: List[str], values: List[str], problems: List[str], ctx: str) -> None:
    for col, val in zip(cols, values):
        if col in JSON_COLUMNS:
            v = val.strip()
            if v.upper() in ("NULL", "''", '""') or v == "":
                continue
            if v.startswith("'"):
                v2 = v[1:-1].replace("''", "'")
                try:
                    json.loads(v2)
                except Exception as exc:                          # noqa: BLE001
                    problems.append(f"{ctx} 列 {col} 的 JSON 无法解析: {exc}")


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    schema_path = next((a for a in args if a.endswith("phm_schema.sql")), None)
    if not schema_path:
        print("必须把 phm_schema.sql 一并传入（用于列名核对）")
        return 2
    schema_cols = parse_schema_columns(pathlib.Path(schema_path).read_text(encoding="utf-8"))
    print(f"[schema] 解析到 {len(schema_cols)} 张表")

    total_problems = 0
    for path in args:
        p = pathlib.Path(path)
        raw = p.read_text(encoding="utf-8")
        clean = strip_sql(raw)
        stmts = split_statements(clean)
        problems: List[str] = []
        n_inserts = n_rows = 0
        if clean.count("(") != clean.count(")"):
            problems.append(f"全文件括号不配平: ( ={clean.count('(')} ) ={clean.count(')')}")
        if clean.count("`") % 2:
            problems.append("反引号数量为奇数，可能有不闭合的标识符")

        for st in stmts:
            m = re.match(r"\s*INSERT\s+(?:IGNORE\s+)?INTO\s+`?(\w+)`?\s*\((.*?)\)\s*(VALUES|SELECT)",
                         st, re.S | re.I)
            if not m:
                continue
            table, cols_raw, kind = m.group(1), m.group(2), m.group(3).upper()
            cols = [c.strip().strip("`") for c in split_top_level(cols_raw)]
            n_inserts += 1
            if table not in schema_cols and table not in YUDao_TABLES:
                problems.append(f"表 {table} 既不在 phm_schema.sql 也不在 yudao 白名单")
            elif table in schema_cols:
                unknown = [c for c in cols if c not in schema_cols[table]]
                if unknown:
                    problems.append(f"表 {table} 出现建表脚本中不存在的列: {unknown}")
            if kind == "VALUES":
                values_part = st[m.end(2) + 1:]
                for idx, tup in enumerate(extract_tuples(values_part), 1):
                    vals = split_top_level(tup)
                    n_rows += 1
                    if len(vals) != len(cols):
                        problems.append(
                            f"表 {table} 第 {idx} 个 VALUES 元组值个数 {len(vals)} ≠ 列数 {len(cols)}")
                    else:
                        check_json_literals(cols, vals, problems, f"表 {table} 第 {idx} 行")
            else:
                if len(cols) == 0:
                    problems.append(f"表 {table} 的 INSERT..SELECT 列清单为空")
        total_problems += len(problems)
        print(f"\n[{p.name}] 语句 {len(stmts)} 条, INSERT {n_inserts} 条, 显式行 {n_rows} 行")
        if problems:
            for pr in problems:
                print("   !!", pr)
        else:
            print("   OK（列数一致 / 列名存在 / JSON 合法 / 括号配平）")
    print(f"\n结论: {'全部通过' if total_problems == 0 else f'{total_problems} 处问题需人工确认'}")
    print("[RESULT]", "PASS" if total_problems == 0 else "FAIL")   # ASCII 标记，供 .cmd 判断
    return 0 if total_problems == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
