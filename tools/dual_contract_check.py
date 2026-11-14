# -*- coding: utf-8 -*-
"""双线 RUL 契约检查（Java ↔ Python），不依赖 JDK，可在 CI 直接跑.

检查三件事：
1. **Java 请求字段/Python 解析字段**是否对齐：Java `AlgoRulReqDTO` 必须有
   `hiSeries`、`thresholdHi`；Python `predict_rul_from_hi` 必须真的读这两个键。
2. **Python 响应字段/Java 读取字段**是否对齐：Java `convertAlgoResp` 读取的
   `rulValue/rulLower/rulUpper/percentiles/metrics/suggestion` 必须由服务端返回。
3. **端到端最小回归**：用 Java 形状的请求（camelCase + hiSeries）直调纯函数，
   断言融合所需字段齐全。模型未训练时输出 SKIP 而不是 FAIL（CI 里先训练）。

用法::

    python tools/dual_contract_check.py            # 需要 artifacts/supervised/latest 存在
    python tools/dual_contract_check.py --no-model # 只做静态字段检查
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALGO = ROOT / "algo"
JAVA_DTO = (ROOT / "yudao/yudao-module-phm/src/main/java/cn/iocoder/yudao/module/phm/"
            "framework/algorithm/dto")
JAVA_RUL_IMPL = (ROOT / "yudao/yudao-module-phm/src/main/java/cn/iocoder/yudao/module/phm/"
                 "service/rul/RulPredictionServiceImpl.java")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def check_static() -> list[str]:
    problems: list[str] = []
    req = _read(JAVA_DTO / "AlgoRulReqDTO.java")
    hi = _read(JAVA_DTO / "AlgoHiSeriesDTO.java") if (JAVA_DTO / "AlgoHiSeriesDTO.java").exists() else ""
    impl = _read(JAVA_RUL_IMPL)
    serve = _read(ALGO / "phm/serve.py")
    supervised = _read(ALGO / "phm/supervised.py")

    for field in ("hiSeries", "thresholdHi"):
        if not re.search(rf"private\s+\w[\w<>, ]*\s+{field}\s*;", req):
            problems.append(f"Java AlgoRulReqDTO 缺少字段 {field}")
        if field not in impl:
            problems.append(f"Java RulPredictionServiceImpl 未使用 {field}")
    for field in ("t", "hi", "hs", "thresholdHi", "source"):
        if not re.search(rf"private\s+\w[\w<>, ]*\s+{field}\s*;", hi):
            problems.append(f"Java AlgoHiSeriesDTO 缺少字段 {field}")
    for key in ('body.get("hiSeries")', 'ser.get("hi")', 'ser.get("hs")', 'body.get("thresholdHi")'):
        if key not in serve:
            problems.append(f"Python serve 未解析 {key}")
    if "SupervisedRulModel" not in serve:
        problems.append("Python serve 未接入监督学习模型")
    if "FEATURE_NAMES" not in supervised:
        problems.append("Python supervised 缺少 FEATURE_NAMES")
    # Java 侧必须真的把两条线结果透出
    for getter in ("setJavaRulValue", "setPythonRulValue", "setFusionMode", "setFusionWeight"):
        if getter not in impl:
            problems.append(f"Java 响应未透出 {getter}")
    return problems


def check_runtime() -> tuple[bool, str]:
    sys.path.insert(0, str(ALGO))
    from phm import serve  # noqa: E402
    from phm import supervised as S  # noqa: E402

    try:
        S.SupervisedRulModel.load(serve.SUPERVISED_DIR)
    except FileNotFoundError:
        return False, "监督模型未训练（先运行 python -m phm.train --mode supervised）"
    frame = {"t": list(range(60)),
             "hi": [95 - i * 0.55 for i in range(60)],
             "hs": [1] * 20 + [2] * 20 + [3] * 20}
    body = {"deviceId": 1, "hiSeries": frame, "thresholdHi": 60.0,
            "confidence": 0.9, "horizonDays": 365}
    out = serve.predict_rul_from_hi(body)
    required = ("rulValue", "rulLower", "rulUpper", "percentiles", "modelCode", "metrics")
    missing = [k for k in required if k not in out]
    if missing:
        return False, f"Python 响应缺少 Java 需要的字段：{missing}"
    if out.get("hiSource") != "JAVA":
        return False, f"hiSource 应为 JAVA，实际 {out.get('hiSource')}"
    if not isinstance(out["rulValue"], (int, float)):
        return False, "rulValue 不是数值"
    return True, json.dumps({k: out[k] for k in required}, ensure_ascii=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="双线 RUL 契约检查")
    ap.add_argument("--no-model", action="store_true", help="只做静态字段检查")
    args = ap.parse_args(argv)

    problems = check_static()
    if problems:
        for p in problems:
            print(f"[FAIL] {p}")
        print("[RESULT] FAIL")
        return 1
    print(f"[OK] 静态字段对齐：Java DTO / Python 解析 / 响应透出")

    if args.no_model:
        print("[RESULT] PASS（跳过运行时）")
        return 0
    ok, msg = check_runtime()
    print(("[OK] " if ok else "[SKIP] ") + msg)
    if not ok and "未训练" not in msg:
        print("[RESULT] FAIL")
        return 1
    print("[RESULT] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
