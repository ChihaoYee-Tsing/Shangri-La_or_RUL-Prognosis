"""Lead 侧独立验证：Java 控制台权限标识 与 SQL 菜单权限标识 是否一致.

三份产物由不同人并行编写（Java Controller、`phm_menu.sql`、`docs/05-API契约.md`），
权限标识不一致是**不会报错但会 403** 的隐蔽故障，因此必须机器化核对。

用法: python tools/permission_check.py <模块src目录> <phm_menu.sql>
"""
from __future__ import annotations

import pathlib
import re
import sys

PREAUTH_RE = re.compile(r"hasPermission\(\s*'([^']+)'\s*\)")
MENU_RE = re.compile(r"'(phm:[a-z]+:[a-z_]+)'")
SQL_MENU_RE = re.compile(r"INSERT\s+INTO\s+`?system_menu`?", re.I)


def main() -> int:
    src = pathlib.Path(sys.argv[1])
    menu = pathlib.Path(sys.argv[2])

    java: dict[str, list[str]] = {}
    for f in src.rglob("*.java"):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for m in PREAUTH_RE.finditer(txt):
            java.setdefault(m.group(1), []).append(str(f.relative_to(src)))

    sql_txt = menu.read_text(encoding="utf-8", errors="ignore")
    sql_perms = sorted(set(MENU_RE.findall(sql_txt)))

    java_perms = sorted(java)
    missing_in_sql = [p for p in java_perms if p not in sql_perms]
    unused_in_java = [p for p in sql_perms if p not in java_perms]

    print(f"Java 使用的权限标识: {len(java_perms)}")
    for p in java_perms:
        print(f"  {p:<28} <- {len(java[p])} 处")
    print(f"SQL 菜单定义的权限标识: {len(sql_perms)}")
    print(f"\n① Java 使用但菜单未定义（前端无法授权，会 403）: {len(missing_in_sql)}")
    for p in missing_in_sql:
        print("  !!", p, java[p])
    print(f"\n② 菜单定义但 Java 未使用（冗余按钮）: {len(unused_in_java)}")
    for p in unused_in_java:
        print("  --", p)
    ok = not missing_in_sql
    print("\n结论:", "一致" if ok else "存在未定义权限（需修复）")
    print("[RESULT]", "PASS" if ok else "FAIL")   # ASCII 标记，供 .cmd 批处理判断
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
