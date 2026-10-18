"""Lead 侧独立验证：演示看板实际调用的每个 API 是否被真实算法服务正确响应.

与"看板对着 mock 自测"不同，本脚本直接对着**正在运行的 `phm.serve`** 请求，
并检查看板代码要读取的字段是否真的存在（字段名不一致会静默显示 `—`）。

用法: python tools/demo_api_check.py [base_url]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9100"
DEMO_JS = pathlib.Path(__file__).resolve().parent.parent / "demo" / "app.js"

#: 看板读取的关键字段 → 在哪个接口断言
EXPECT = {
    "/api/v1/demo/devices": ["deviceId", "deviceCode", "deviceName", "category",
                             "lifecycleStageName", "statusName", "hiScore", "healthLevelName"],
    "/api/v1/health-index/calculate": ["deviceInfo", "hiScore", "healthLevelName",
                                       "degradationStage", "method", "subScores", "topFactors"],
    "/api/v1/health-index/trend": ["calcTime", "hiScore", "healthLevelName"],
    "/api/v1/rul/predict": ["rulMedian", "rulLower", "rulUpper", "warningLevelName",
                            "degradationModel", "curve", "params", "percentiles"],
    "/api/v1/alarm/list": ["level", "levelName", "alarmTypeName", "message", "statusName"],
    "/api/v1/model/list": ["modelCode", "modelName", "algorithmType", "rmse", "mae", "score"],
    "/api/v1/reliability/weibull": ["beta", "eta", "mtbf", "b10", "b50", "curveX", "curveY"],
    "/api/v1/health/deviations": ["mode", "family", "params", "t", "z", "currentZ",
                                  "topOffenders", "scaleType", "baselineRows"],
    "/api/v1/health/degradation": ["fpt", "stages", "alarmThreshold", "t", "x", "sampleCount"],
    "/api/v1/health": ["status", "version", "models"],
}
POST_BODY = {
    "/api/v1/health-index/calculate": {"deviceId": 1},
    "/api/v1/rul/predict": {"deviceId": 1},
    "/api/v1/reliability/weibull": {"deviceId": 1},
}
QUERY = {"/api/v1/health-index/trend": "?deviceId=1", "/api/v1/alarm/list": "?deviceId=",
         "/api/v1/health/deviations": "?deviceId=1", "/api/v1/health/degradation": "?deviceId=1"}


def call(path: str):
    url = BASE + path + QUERY.get(path, "")
    data = None
    method = "GET"
    if path in POST_BODY:
        data = json.dumps(POST_BODY[path]).encode()
        method = "POST"
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = resp.read().decode("utf-8")
        return resp.status, json.loads(body) if body.strip() else None


def main() -> int:
    js = DEMO_JS.read_text(encoding="utf-8", errors="ignore")
    used = sorted(set(re.findall(r"api/v1/[A-Za-z0-9_\-/]+", js)))
    print(f"看板中出现的接口路径: {len(used)}")
    for u in used:
        print("   ", u)
    print()
    fails = 0
    for path, fields in EXPECT.items():
        try:
            status, data = call(path)
        except urllib.error.HTTPError as e:
            print(f"[HTTP {e.code}] {path}"); fails += 1; continue
        except Exception as e:                       # noqa: BLE001
            print(f"[FAIL] {path}: {e}"); fails += 1; continue
        sample = data[0] if isinstance(data, list) and data else data
        missing = [f for f in fields if not isinstance(sample, dict) or f not in sample]
        size = len(data) if isinstance(data, list) else len(json.dumps(data, ensure_ascii=False))
        flag = "OK " if not missing else "MISS"
        print(f"[{flag}] {path:<38} status={status} 元素/长度={size:<6} 缺失字段={missing}")
        if missing:
            fails += 1

    # ---- 额外：参数级偏离度的**布局契约**（z 行=样本、列=参数；前端热图按此绘制）----
    # 这一条是被实际 bug 逼出来的：绘制函数曾按 [参数][样本] 实现，与契约相反，
    # 由 tools/demo_draw_check.js 抓出。此处从接口侧再锁一次。
    try:
        _st, dev = call("/api/v1/health/deviations")
        z = dev.get("z") or []
        params = dev.get("params") or []
        ok_layout = (len(z) == dev.get("sampleCount")
                     and bool(z) and len(z[0]) == len(params)
                     and isinstance(dev.get("maxAbsZ"), (int, float)))
        print(f"[{'OK ' if ok_layout else 'MISS'}] deviations 布局契约            "
              f"z={len(z)}x{len(z[0]) if z else 0} params={len(params)} "
              f"maxAbsZ={dev.get('maxAbsZ')}")
        if not ok_layout:
            fails += 1
    except Exception as exc:                          # noqa: BLE001
        print(f"[FAIL] deviations 布局契约: {exc}")
        fails += 1

    # ---- 额外：前端接线静态检查（引用的函数必须存在、脚本必须被引入）----
    src = js
    hook = DEMO_JS.parent / "deviation.js"
    required = ["arr", "clamp", "numSmart", "textOf", "isNil", "esc", "mountChart",
                "loadDeviationPanels", "deviationHtml", "fptHtml", "drawDeviationHeatmap"]
    missing_fn = []
    for n in required:
        found = (f"function {n}(" in src
                 or re.search(rf"\b{n}\s*[:=]\s*function", src)
                 or re.search(rf"(?:var|let|const)\s+{n}\b", src))
        if not found:
            missing_fn.append(n)
    html = (DEMO_JS.parent / "index.html").read_text(encoding="utf-8", errors="ignore")
    wired = hook.exists() and ("deviation.js" in html)
    ok_front = (not missing_fn) and wired
    print(f"[{'OK ' if ok_front else 'MISS'}] 前端接线检查                "
          f"缺定义={missing_fn or '无'} deviation.js存在={hook.exists()} 已引入={('deviation.js' in html)}")
    if not ok_front:
        fails += 1

    # ---- 额外：参数级偏离度的"外部数据模式"（Java 传真实数据时必须走这条，不能回退演示数据）----
    import random
    random.seed(0)
    base = [[round(25 + random.gauss(0, 0.2), 3)] for _ in range(30)]
    cur = [[round(24.0 + random.gauss(0, 0.2), 3)] for _ in range(10)]
    try:
        req = urllib.request.Request(
            BASE + "/api/v1/health/deviations",
            data=json.dumps({"baseline": base, "readings": cur,
                             "codes": ["uv_intensity_mw"]}).encode(),
            method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            ext = json.loads(resp.read().decode("utf-8"))
        ok_ext = (ext.get("mode") == "external" and ext.get("baselineRows") == 30
                  and len(ext.get("z") or []) == 40)
        print(f"[{'OK ' if ok_ext else 'MISS'}] 外部数据模式 deviations      "
              f"mode={ext.get('mode')} baselineRows={ext.get('baselineRows')} "
              f"currentZ={ext.get('currentZ')}")
        if not ok_ext:
            fails += 1
    except Exception as exc:                          # noqa: BLE001
        print(f"[FAIL] 外部数据模式 deviations: {exc}")
        fails += 1

    print()
    print("结论:", "全部接口与字段契约一致" if fails == 0 else f"{fails} 处问题")
    print("[RESULT]", "PASS" if fails == 0 else "FAIL")   # ASCII 标记，供 .cmd 批处理判断
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
