"""契约漂移检查：Java 控制器实际暴露的路径/权限 ↔ `docs/05-API契约.md` 声明的路径/权限.

为什么需要：本项目是"契约先行"（docs/05 是 Java/Vue/Python 三方唯一接口契约），
但契约是文档、代码是实现，两边会悄悄漂移。已经有过真实教训（7 行包名错位、
3 个菜单冗余权限、2 张表缺审计列），因此把"路径"这一维度也做成可自动核对的检查。

检查内容：
1. 从 Java `@RequestMapping`（类级）+ `@GetMapping/@PostMapping/@PutMapping/@DeleteMapping`
   （方法级）拼出完整路径，解析 `ApiConstants.ADMIN_API_PREFIX` / `XxxController.PREFIX` 常量；
2. 从 `docs/05-API契约.md` 提取所有 `` `/admin-api/phm/...` `` 路径；
3. 双向比对，报告"文档有代码无"（前端会 404）与"代码有文档无"（契约不完整）。

用法: python tools/contract_check.py <模块src目录> <docs/05-API契约.md>
"""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Dict, List, Set, Tuple

CLASS_MAPPING_RE = re.compile(r'@RequestMapping\(\s*([^)]+?)\s*\)', re.S)
METHOD_MAPPING_RE = re.compile(
    r'@(Get|Post|Put|Delete)Mapping\(\s*(?:value\s*=\s*)?(?:"([^"]*)"|([^)\s,]+))?\s*\)')
PREAUTH_RE = re.compile(r"hasPermission\(\s*'([^']+)'\s*\)")
#: 类内常量声明，如 `public static final String PREFIX = ApiConstants.ADMIN_API_PREFIX;`
ZERO_REQ_PREFIX_RE = re.compile(r"(?<![A-Za-z0-9_])PREFIX\s*=\s*([A-Za-z0-9_.\"/]*)\s*;")
#: 契约里路径可能带查询串（如 `/admin-api/phm/model/get?id=`），要一并匹配并去掉查询串
DOC_PATH_RE = re.compile(r"`(/admin-api/phm/[A-Za-z0-9_\-/]+)(?:\?[^`]*)?`")

#: Spring 里常见的占位常量 → 实际值
#: 新版 yudao 由 WebProperties(adminApi.prefix="/admin-api", controller="**.controller.admin.**")
#: 统一加前缀，控制器里只写纯路径；此处建模该规则，保证契约路径仍是 /admin-api/phm/...
CONST_VALUES = {
    "ApiConstants.ADMIN_API_PREFIX": "/admin-api",
}
AUTO_ADMIN_PREFIX = "/admin-api"
ADMIN_PKG_MARK = "/controller/admin/"


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def resolve_expr(expr: str, consts: Dict[str, str]) -> str:
    """把 `PREFIX + "/phm/device"` 之类的表达式还原成字面路径。

    注意：类级注解常写成 `DeviceController.PREFIX + "/phm/device"`（自引用常量），
    而常量声明是 `PREFIX = ApiConstants.ADMIN_API_PREFIX`——查找时要兼顾
    "全名"与"最后一段"两种键，否则该控制器会被整片漏掉（本项目实测踩到过）。
    """
    parts = [p.strip() for p in expr.split("+")]
    out = ""
    for p in parts:
        p = p.strip().strip('"')
        if not p:
            continue
        short = p.split(".")[-1]
        # 注意：必须用 is None 判断，不能用 or 链 —— `PREFIX = ""` 是合法值，
        # 空串在 or 链里会被当成"未命中"，从而回退成字面量 "PREFIX"（真实踩过）。
        val = consts.get(p)
        if val is None:
            val = consts.get(short)
        if val is None:
            val = CONST_VALUES.get(p)
        if val is None:
            val = CONST_VALUES.get(short)
        out += (p if val is None else val)
    return out


def collect_java(src: pathlib.Path) -> Tuple[Set[str], Dict[str, List[str]]]:
    paths: Set[str] = set()
    perms: Dict[str, List[str]] = {}
    for f in sorted(src.rglob("*.java")):
        raw = f.read_text(encoding="utf-8", errors="ignore")
        txt = strip_comments(raw)
        if "@RestController" not in txt and "@RequestMapping" not in txt:
            continue
        consts: Dict[str, str] = {}
        for m in ZERO_REQ_PREFIX_RE.finditer(txt):
            val = m.group(1).strip().strip('"')
            # 常量本身可能又指向另一个常量（PREFIX = ApiConstants.ADMIN_API_PREFIX），
            # 必须递归映射到字面值，否则类级注解会解析失败、整个控制器被漏掉。
            consts["PREFIX"] = CONST_VALUES.get(val, val)
        cm = CLASS_MAPPING_RE.search(txt)
        if not cm:
            continue
        base = resolve_expr(cm.group(1), consts)
        if not base.startswith("/"):
            continue
        for mm in METHOD_MAPPING_RE.finditer(txt):
            sub = mm.group(2) or mm.group(3) or ""
            full = (base.rstrip("/") + (sub if sub.startswith("/") else "/" + sub)).rstrip("/")
            # controller.admin 包：框架会自动加 /admin-api；这里补回来以核对契约
            rel_posix = f.as_posix()
            if ADMIN_PKG_MARK in rel_posix and not full.startswith(AUTO_ADMIN_PREFIX):
                full = AUTO_ADMIN_PREFIX + full
            paths.add(full)
            # 该方法的权限：取映射之后 400 字符内出现的 hasPermission
            tail = txt[mm.end(): mm.end() + 400]
            pm = PREAUTH_RE.search(tail)
            perms.setdefault(full, [])
            if pm:
                perms[full].append(pm.group(1))
    return paths, perms


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = pathlib.Path(sys.argv[1])
    if len(sys.argv) >= 3:
        doc_path = pathlib.Path(sys.argv[2])
    else:
        # 默认自动定位契约文件：这样调用方（尤其是 .cmd 批处理）不需要在命令行里
        # 写出含中文的文件名——cmd 按 GBK 解析 .cmd 时中文会被拆成非法命令。
        cands = sorted(pathlib.Path("docs").glob("05-API*.md"))
        doc_path = cands[0] if cands else pathlib.Path("docs") / "05-API契约.md"
    doc = doc_path.read_text(encoding="utf-8")
    print(f"契约文件: {doc_path}")

    java_paths, java_perms = collect_java(src)
    doc_paths = set(DOC_PATH_RE.findall(doc))
    # 契约里带参数或子资源的写法归一化
    norm = lambda s: s.rstrip("/")
    java_paths = {norm(p) for p in java_paths}
    doc_paths = {norm(p) for p in doc_paths}

    only_doc = sorted(doc_paths - java_paths)
    only_java = sorted(java_paths - doc_paths)

    print(f"Java 暴露路径: {len(java_paths)}")
    for p in sorted(java_paths):
        print(f"   {p:<52} {','.join(java_perms.get(p, [])) or '(无 @PreAuthorize)'}")
    print(f"\n契约声明路径: {len(doc_paths)}")
    print(f"\n① 契约有、Java 无（前端调用会 404）: {len(only_doc)}")
    for p in only_doc:
        print("   !!", p)
    print(f"② Java 有、契约未写（契约不完整）: {len(only_java)}")
    for p in only_java:
        print("   --", p)
    no_perm = [p for p in sorted(java_paths) if not java_perms.get(p)]
    print(f"③ 缺 @PreAuthorize 的接口: {len(no_perm)}")
    for p in no_perm:
        print("   ??", p)

    # 只把"契约有而实现无"视为失败（会导致前端 404）；其余为提示
    ok = not only_doc
    print()
    print("[RESULT]", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
