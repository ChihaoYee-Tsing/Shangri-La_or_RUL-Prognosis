"""Lead 侧独立验证：Java 模块的跨文件符号一致性与重名冲突检查.

不依赖 JDK，检查三件事：
1. 是否存在**同一全限定名被两个文件定义**（并行开发最典型的事故）；
2. 每个 `import cn.iocoder.yudao.module.phm.*` 指向的类**是否真实存在**；
3. `package` 声明是否与目录结构一致。

用法: python tools/java_symbol_check.py <模块根目录>
"""
from __future__ import annotations

import collections
import pathlib
import re
import sys

PKG_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?(cn\.iocoder\.yudao\.module\.phm[\w.]*)\s*;", re.M)
#: yudao（ruoyi-vue-pro）共享基础设施命名空间下的已知子包；
#: 出现**其它** `cn.iocoder.yudao.framework.x` import 时应高度怀疑是把模块内私有包
#: 错写成了框架共享命名空间（本项目真实发生过：J2 把 PhmAlgorithmClient 写成
#: `cn.iocoder.yudao.framework.algorithm.*`，会导致编译失败）。
KNOWN_FRAMEWORK_PKGS = {
    "common", "mybatis", "security", "web", "tenant", "quartz", "job", "excel",
    "monitor", "desensitize", "captcha", "redis", "mq", "ip", "json", "apilog",
    "sms", "pay", "env", "jackson", "translate", "swagger", "datapermission",
    "dict", "banner", "errorcode", "file", "idempotent", "ratelimiter", "sign",
    "protection", "encrypt", "trace", "package", "socket", "rpc", "ai", "flowable",
    "bpm", "excel", "test", "tools", "util",
}
FW_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?(cn\.iocoder\.yudao\.framework\.([\w.]+))\s*;", re.M)
NS = "cn.iocoder.yudao.module.phm"


def main() -> int:
    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    files = sorted(p for p in root.rglob("*.java"))
    defined: dict[str, pathlib.Path] = {}
    dup: dict[str, list[str]] = collections.defaultdict(list)
    pkg_mismatch: list[str] = []
    for f in files:
        txt = f.read_text(encoding="utf-8", errors="ignore")
        m = PKG_RE.search(txt)
        pkg = m.group(1) if m else ""
        fqn = f"{pkg}.{f.stem}"
        defined[fqn] = f
        dup[fqn].append(str(f.relative_to(root)))
        rel = f.relative_to(root)
        if pkg.startswith(NS + "."):
            expect = pkg[len(NS) + 1:].replace(".", "/")
            actual = str(rel.parent).replace("\\", "/")
            if not actual.endswith(expect):
                pkg_mismatch.append(f"{rel}: package={pkg} 与目录 {actual} 不一致")

    missing: list[tuple[str, str]] = []
    outer_class_imports: list[tuple[str, str]] = []
    suspicious_fw: list[tuple[str, str]] = []
    for f in files:
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for m in IMPORT_RE.finditer(txt):
            fqn = m.group(1)
            if fqn in defined:
                continue
            # 可能是内部类/静态成员导入（如 ...HealthIndexService.HealthIndexPageReqVO）
            outer = fqn.rsplit(".", 1)[0]
            if outer in defined:
                outer_class_imports.append((str(f.relative_to(root)), fqn))
                continue
            missing.append((str(f.relative_to(root)), fqn))
        for m in FW_IMPORT_RE.finditer(txt):
            top = m.group(2).split(".")[0]
            if top not in KNOWN_FRAMEWORK_PKGS:
                suspicious_fw.append((str(f.relative_to(root)), m.group(1)))

    print(f"文件数: {len(files)}")
    print(f"定义的全限定类: {len(defined)}")
    print(f"重名类（同一 FQN 多文件）: {sum(1 for v in dup.values() if len(v) > 1)}")
    for fqn, paths in dup.items():
        if len(paths) > 1:
            print(f"  !! {fqn} <- {paths}")
    print(f"package 与目录不一致: {len(pkg_mismatch)}")
    for line in pkg_mismatch:
        print("  !!", line)
    print(f"缺失的模块内 import: {len(missing)}")
    for f, fqn in missing:
        print(f"  !! {f} 引用不存在的 {fqn}")
    print(f"内部类/成员导入（正常，需人工确认）: {len(outer_class_imports)}")
    print(f"可疑的 cn.iocoder.yudao.framework.* import（疑似命名空间错位）: {len(suspicious_fw)}")
    for f, fqn in suspicious_fw:
        print(f"  !! {f} -> {fqn}")
    ok = (not any(len(v) > 1 for v in dup.values()) and not missing and not pkg_mismatch
          and not suspicious_fw)
    print("结论:", "通过" if ok else "存在问题")
    print("[RESULT]", "PASS" if ok else "FAIL")   # ASCII 标记，供 .cmd 批处理判断（勿依赖中文）
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
