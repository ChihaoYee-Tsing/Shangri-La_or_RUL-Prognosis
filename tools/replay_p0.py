"""Run the P0 acceptance replay against a fresh, local test tenant.

First provision an unused test asset (accumulated hours 0) and an enabled sensor
using key shaker_amp_error_mm. No health, prediction or alarm rows are seeded.
Use PHM_TEST_TOKEN for the local Yudao access token.
"""
import argparse
import concurrent.futures
from datetime import date, timedelta
import json
import os
import urllib.parse
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:14880")
    parser.add_argument("--tenant", default="1")
    parser.add_argument("--device", type=int, required=True)
    parser.add_argument("--sensor", required=True)
    args = parser.parse_args()
    origin = urllib.parse.urlsplit(args.origin)
    if origin.hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("Replay must target loopback")
    token = os.environ["PHM_TEST_TOKEN"]
    headers = {"Authorization": "Bearer " + token, "tenant-id": args.tenant, "Content-Type": "application/json"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, body=None, expect_error=False):
        request = urllib.request.Request(args.origin.rstrip("/") + "/admin-api/phm/" + path,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers=headers)
        with opener.open(request, timeout=30) as response:
            result = json.load(response)
        if expect_error:
            assert result["code"] != 0, (path, result)
            return
        assert result["code"] == 0, (path, result)
        return result["data"]

    device = args.device
    day = date.today() - timedelta(days=1)
    old_day = day - timedelta(days=11)
    key = "shaker_amp_error_mm"
    assert call(f"device/get?id={device}")["accumulatedHours"] == 0, "Use a fresh fixture"
    run = {"deviceId": device, "runDate": str(day), "runHours": 8.5, "startCount": 2, "loadRatio": 0.6,
           "envTemp": 24, "envHumidity": 48}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        assert all(pool.map(lambda _: call("ingest/run-log", run), range(4)))
    assert call(f"device/get?id={device}")["accumulatedHours"] == 9
    assert call("ingest/run-log", {**run, "runHours": 5.2})
    assert call(f"device/get?id={device}")["accumulatedHours"] == 5
    call("ingest/run-log", {**run, "runHours": 25}, expect_error=True)
    assert call(f"device/get?id={device}")["accumulatedHours"] == 5
    print("PASS concurrent run-log replay, downward correction, range validation")

    def sample(when, time, value, **extra):
        return {"sensorCode": args.sensor, "metricKey": key, "ts": f"{when}T{time}", "value": value, **extra}

    samples = [sample(old_day + timedelta(days=i), "08:00:00", 0.02 + 0.01 * i) for i in range(12)]
    batch = {"deviceId": device, "items": list(reversed(samples))}
    first = call("ingest/measurement", batch)
    assert first["accepted"] == 12 and first["rejected"] == 0, first
    repeat = call("ingest/measurement", batch)
    assert repeat["accepted"] == 0 and repeat["duplicates"] == 12, repeat
    mixed = call("ingest/measurement", {"deviceId": device, "items": [
        sample(old_day, "06:00:00", 0.03),
        sample(day, "09:00:00", 99, quality=2),
        sample(day, "08:00:00", 100),
        {**samples[-1], "metricKey": "wrong_key"},
        {"sensorCode": args.sensor, "value": 0.1}
    ]})
    assert mixed["accepted"] == 2 and mixed["duplicates"] == 0 and mixed["rejected"] == 3, mixed
    print("PASS measurement replay, late arrival, quality and malformed items")

    fault = {"deviceId": device, "faultCode": "QA-F01", "faultName": "测试：振幅跟踪异常", "faultLevel": 3,
             "occurTime": f"{day}T09:00:00"}
    fault_id = call("ingest/fault", fault)
    assert call("ingest/fault", {**fault, "recoverTime": f"{day}T10:30:00", "downtimeHours": 1.5}) == fault_id
    maint = {"deviceId": device, "maintNo": "QA-W01", "maintType": "REPAIR", "planFlag": 0,
             "startTime": f"{day}T09:30:00", "endTime": f"{day}T10:30:00", "source": "WORK_ORDER",
             "result": "OK", "faultId": fault_id}
    maint_id = call("ingest/maintenance", maint)
    assert call("ingest/maintenance", maint) == maint_id
    call("ingest/maintenance", {**maint, "faultId": 99999999}, expect_error=True)
    print("PASS event deduplication, late recovery, foreign fault validation")

    hi = call("health-index/calculate", {"deviceId": device, "save": True})
    snapshot = hi["featureSnapshot"]
    assert snapshot["metricKey"] == key and snapshot["measurementDays"] == 12, snapshot
    assert snapshot["lastValidMeasurement"].startswith(f"{day}T08:00"), snapshot
    assert snapshot["runRecordDays"] == snapshot["faultRecords"] == snapshot["maintenanceRecords"] == 1, snapshot
    rul = call("rul/predict", {"deviceId": device, "threshold": 0.132, "save": True})
    saved = call(f"rul/latest?deviceId={device}")
    audit = saved["params"]["input"]
    assert saved["id"] == rul["id"] and audit["source"] == "MEASUREMENT_DAILY", saved
    assert audit["metricKey"] == key and audit["pointCount"] == 12 and audit["cutoff"] == str(day), audit
    assert saved["params"]["route"]["modelSource"] == "BUILT_IN", saved["params"]
    assert rul["rulValue"] < 90, rul
    assert call(f"alarm/scan?deviceId={device}", {}) >= 1
    assert call(f"alarm/scan?deviceId={device}", {}) == 0
    alarms = call(f"alarm/page?deviceId={device}&pageNo=1&pageSize=10")
    assert any(row["alarmType"] == "RUL_SHORT" and row["alarmTypeName"] == "剩余寿命不足"
               and row["message"] for row in alarms["list"]), alarms
    print(f"PASS inputs → HI {hi['hiScore']} → persisted RUL {rul['rulValue']} DAY → alarm/page ({alarms['total']})")


if __name__ == "__main__":
    main()
