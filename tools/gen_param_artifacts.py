"""从 `phm.paramspec` 生成两件派生产物，保证"代码是唯一事实源、文档与 SQL 不会漂移"：

1. `yudao/sql/phm_sensor_seed.sql`  —— 演示设备的测点种子数据（最小可行集 + 扩展集）
2. `docs/12-设备参数清单与采集SOP.md`  —— 参数清单/失效模式/采样率/SOP/表结构映射

用法（在 phm-system 目录下）::

    python tools/gen_param_artifacts.py            # 生成两个文件
    python tools/gen_param_artifacts.py --check    # 只校验是否与当前生成结果一致（CI 用）

为什么用生成而不是手写：参数清单是"活的"（会随现场数据与专家意见调整），凡是手写一份
文档 + 一份 SQL 的地方，迟早会出现两边不一致。生成器让二者从同一份数据同时产出，
`--check` 模式可以在自检里发现"改了 paramspec 却忘了重新生成"。
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "algo"))

from phm import paramspec as P  # noqa: E402

SQL_PATH = ROOT / "yudao" / "sql" / "phm_sensor_seed.sql"
DOC_PATH = ROOT / "docs" / "12-设备参数清单与采集SOP.md"

#: 演示设备（**只按 device_code 关联**，不硬编码自增 ID；与 phm_demo_data.sql 一致）
DEMO_DEVICES = [
    ("SLA", "sla_printer", "光固化3D打印机"),
    ("VIB", "force_bench", "振动实验台"),
    ("CA2", "force_bench", "三维测力跑台"),
    ("3D", "sla_printer", "3D打印机"),
]


def _sql_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "''")


def build_sql() -> str:
    lines: list[str] = []
    lines.append("-- =====================================================================")
    lines.append("--  PHM 模块 · 测点（phm_sensor）种子数据")
    lines.append("-- ---------------------------------------------------------------------")
    lines.append("--  【本文件由 tools/gen_param_artifacts.py 自动生成，请勿手工修改】")
    lines.append("--  数据源：algo/phm/paramspec.py（设备参数库，单一事实源）")
    lines.append("--  内容  ：4 台演示设备的最小可行参数集 + 扩展参数（仅可采集项；")
    lines.append("--            「单次打印成功率」等人工统计指标不进测点表）")
    lines.append("--  依赖  ：phm_schema.sql（phm_device / phm_sensor 已建）；phm_demo_data.sql 已插入设备")
    lines.append("--  关联  ：按 `device_code` 关联 `phm_device`（tenant_id=0），脚本内**不硬编码设备自增 ID**")
    lines.append("--  范围  ：仅处理 tenant_id = 0 的 4 台演示设备（SLA / VIB / CA2 / 3D）")
    lines.append("--  执行  ：mysql -uroot -p yudao < phm_sensor_seed.sql")
    lines.append("--  幂等  ：先删除本脚本在【同一租户 + 这 4 台设备】下的测点，再插入（可重复执行）")
    lines.append("-- =====================================================================")
    lines.append("SET NAMES utf8mb4;")
    lines.append("")
    lines.append("-- ---------------------------------------------------------------------")
    lines.append("-- 0. 前置校验：4 台演示设备必须已存在（期望 demo_devices_found = 4）")
    lines.append("-- ---------------------------------------------------------------------")
    lines.append("SELECT COUNT(*) AS demo_devices_found FROM `phm_device`")
    lines.append(" WHERE `tenant_id` = 0 AND `deleted` = b'0'")
    lines.append("   AND `device_code` IN ('SLA', 'VIB', 'CA2', '3D');")
    lines.append("")
    lines.append("-- ---------------------------------------------------------------------")
    lines.append("-- 1. 幂等清理：**限定 tenant_id + 本脚本负责的演示设备 + 编码前缀**")
    lines.append("--    （不再对全库按前缀删除，避免误删其他租户或其他设备的测点）")
    lines.append("-- ---------------------------------------------------------------------")
    lines.append("DELETE FROM `phm_sensor`")
    lines.append(" WHERE `tenant_id` = 0")
    lines.append("   AND `device_id` IN (SELECT `id` FROM `phm_device`")
    lines.append("        WHERE `tenant_id` = 0 AND `deleted` = b'0'")
    lines.append("          AND `device_code` IN ('SLA', 'VIB', 'CA2', '3D'))")
    lines.append("   AND (`sensor_code` LIKE 'SLA-%' OR `sensor_code` LIKE 'FRC-%'")
    lines.append("        OR `sensor_code` LIKE 'EXO-%' OR `sensor_code` LIKE 'GEN-%');")
    lines.append("")

    total = 0
    for code, family, name in DEMO_DEVICES:
        rows = P.to_sensor_rows(device_id=0, family=family, include_extended=True)
        total += len(rows)
        lines.append("-- ---------------------------------------------------------------------")
        lines.append(f"-- {name}（device_code={code}）· {P.get_family(family).name} · {len(rows)} 个测点")
        lines.append("--   通过 device_code 关联 phm_device；设备不存在时本段不会插入任何行（不会产生孤儿测点）")
        lines.append("-- ---------------------------------------------------------------------")
        cols = ["device_id", "sensor_code", "sensor_name", "sensor_type", "metric_key",
                "unit", "sample_rate", "position", "normal_range", "enabled",
                "creator", "updater", "deleted", "tenant_id"]
        lines.append("INSERT INTO `phm_sensor` (" + ", ".join(f"`{c}`" for c in cols) + ")")
        lines.append("SELECT d.id, v.sensor_code, v.sensor_name, v.sensor_type, v.metric_key,")
        lines.append("       v.unit, v.sample_rate, v.position, v.normal_range, v.enabled,")
        lines.append("       'gen-param-artifacts', NULL, b'0', 0")
        lines.append("FROM (")
        values = []
        for r in rows:
            def q(v):
                if v is None:
                    return "NULL"
                if isinstance(v, (int, float)):
                    return str(v)
                return "'" + _sql_escape(str(v)) + "'"
            values.append("  SELECT " + ", ".join([
                q(r["sensor_code"]) + " AS sensor_code", q(r["sensor_name"]) + " AS sensor_name",
                q(r["sensor_type"]) + " AS sensor_type", q(r["metric_key"]) + " AS metric_key",
                q(r["unit"]) + " AS unit", q(r["sample_rate"]) + " AS sample_rate",
                q(r["position"]) + " AS position", q(r["normal_range"]) + " AS normal_range",
                q(r["enabled"]) + " AS enabled",
            ]))
        lines.append("\n  UNION ALL\n".join(values))
        lines.append(") v")
        lines.append(f"JOIN `phm_device` d ON d.`device_code` = '{code}'")
        lines.append(" AND d.`tenant_id` = 0 AND d.`deleted` = b'0';")
        lines.append("")

    lines.append("-- ---------------------------------------------------------------------")
    lines.append(f"-- 合计 {total} 个测点；全部来自 algo/phm/paramspec.py")
    lines.append("-- 校验（期望 sensor_count = " + str(total) + "）：")
    lines.append("SELECT COUNT(*) AS sensor_count FROM `phm_sensor`")
    lines.append(" WHERE `tenant_id` = 0 AND `creator` = 'gen-param-artifacts';")
    lines.append("-- 关联完整性校验（期望 orphan_count = 0）：")
    lines.append("SELECT COUNT(*) AS orphan_count FROM `phm_sensor` s")
    lines.append(" LEFT JOIN `phm_device` d ON d.`id` = s.`device_id` AND d.`deleted` = b'0'")
    lines.append(" WHERE s.`deleted` = b'0' AND d.`id` IS NULL;")
    lines.append("-- ---------------------------------------------------------------------")
    return "\n".join(lines) + "\n"


def build_doc() -> str:
    fams = P.families()
    out: list[str] = []
    out.append("# 12 设备参数清单与采集 SOP")
    out.append("")
    out.append("> **本篇解决什么问题**：回答「要预测这些设备的寿命，到底该采什么参数」——这是把算法落到")
    out.append("> 现场的第一步，也是论文\"实验设计\"一章的素材。")
    out.append(">")
    out.append("> **本文件由 `tools/gen_param_artifacts.py` 从 `algo/phm/paramspec.py` 自动生成，请勿手工修改**；")
    out.append("> 参数库改完后重新生成即可（`python tools/gen_param_artifacts.py`）。同源产物还有")
    out.append("> `yudao/sql/phm_sensor_seed.sql`（测点种子数据），二者与代码永不漂移。")
    out.append("")
    out.append("## 0. 参数分类框架（按类去找，比按设备去找不易漏）")
    out.append("")
    out.append("| 类别 | 作用 | 在健康指数中的角色 |")
    out.append("| --- | --- | --- |")
    for k, desc in P.CATEGORIES.items():
        role = "**协变量**：必采，但不作为退化指标（否则「设备变忙」会被误判成「设备变差」）" if k == "A" \
            else ("**最核心的退化指标**，直接对应功能退化" if k == "B"
                  else ("强退化指标：效率下降的直接体现" if k == "C"
                        else ("强退化指标，通常要求较高采样率" if k == "D"
                              else "部分设备的核心（电池、光敏树脂等）")))
        out.append(f"| **{k}** {desc.split('（')[0]} | {desc} | {role} |")
    out.append("")
    out.append("**三条选参数原则**")
    out.append("")
    out.append("1. **优先选能反映功能退化的，而不是容易测的。** 温度曲线往往只是工况的镜像；")
    out.append("   精度、效率、间隙才随磨损变化。")
    out.append("2. **工况参数必须一起采。** 不记录负载/设定值，就永远分不清「变差」和「变忙」")
    out.append("   （Lei 2018 §6 也把「故障引起的微弱变化被时变工况淹没」列为挑战）。")
    out.append("3. **先测 3–5 个，不要一次上 20 个。** 参数越多，基线期数据质量要求越高。")
    out.append("")
    out.append("## 1. 设备族与参数清单")
    out.append("")

    for code, fam in fams.items():
        out.append(f"### 1.{list(fams).index(code) + 1} {fam.name}（`{code}`）")
        out.append("")
        out.append(f"**退化链条**：{fam.degradation_chain}")
        if fam.note:
            out.append("")
            out.append(f"> {fam.note}")
        out.append("")
        out.append("| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |")
        out.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for p in fam.params:
            rate = f"{p.sample_rate} Hz" if p.sample_rate else "按层/按次"
            out.append(
                f"| {p.name} | `{p.code}` | {p.unit} | {p.category} | {p.sensor_type} | {rate} "
                f"| {'✅' if p.minimal else '—'} | {'✅' if p.degrades else '协变量' if p.category == 'A' else '—'} "
                f"| {'✅' if p.measurable else '⚠ 人工统计'} | {p.failure_mode} |")
        out.append("")
        mini = [p for p in fam.params if p.minimal and p.measurable]
        ext = [p for p in fam.params if not p.minimal and p.measurable]
        skipped = [p for p in fam.params if not p.measurable]
        out.append(f"**第一期最小可行集（{len(mini)} 个）**："
                   + "、".join(f"`{p.code}`" for p in mini))
        out.append("")
        if ext:
            out.append(f"**二期扩展（{len(ext)} 个）**：" + "、".join(f"`{p.code}`" for p in ext))
            out.append("")
        if skipped:
            out.append(f"**不进测点表（{len(skipped)} 个，需人工/系统统计）**：" +
                       "、".join(f"`{p.code}`（{p.name}）" for p in skipped))
            out.append("")

    out.append("## 2. 采集 SOP（基线期 → 退化期）")
    out.append("")
    out.append("1. **基线期采集**：设备处于正常状态，至少 **2 周 / ≥100 个采样点**，覆盖典型工况；")
    out.append("   同时记录工况参数（负载、设定值、环境温湿度），否则后续无法剥离工况影响。")
    out.append("2. **采样频率**：结构类（振动）≥1 kHz；电流/温度 1 Hz；按层/按次类随工艺节拍；")
    out.append("   低频设备（无过程量）只采运行、维保、故障三类事件，走可靠性统计主线。")
    out.append("3. **标定锚点**：至少等到**一台设备跑到失效**后回头标定 `scale`（多少倍基线波动算失效）；")
    out.append("   在此之前用 `explicit` 模式手工填「失效时的指标值」，并标注为经验值。")
    out.append("4. **数据治理**：统一单位/时区；缺失值显式标注（不要填充后再算）；")
    out.append("   异常值先区分「传感器故障」与「设备真实异常」，前者剔除、后者必须保留。")
    out.append("5. **维保后重采基线**：更换光源/离型膜/传感器后，基线统计量必须重算，")
    out.append("   否则会把「刚修好」误判成「还在退化」。")
    out.append("")
    out.append("## 3. 与数据库表结构的映射")
    out.append("")
    out.append("| `paramspec` 字段 | `phm_sensor` 列 | 说明 |")
    out.append("| --- | --- | --- |")
    out.append("| `code` | `metric_key` | 指标键，与 `phm_measurement.metric_key` 对应 |")
    out.append("| `name` | `sensor_name` | 测点中文名 |")
    out.append("| `sensor_type` | `sensor_type` | 见下表枚举 |")
    out.append("| `unit` | `unit` | 单位 |")
    out.append("| `sample_rate` | `sample_rate` | Hz；按层/按次采集为 NULL |")
    out.append("| `position` | `position` | 安装位置 |")
    out.append("| `center ± 3σ` | `normal_range` | 正常范围 JSON `[min,max]` |")
    out.append("")
    out.append("**`sensor_type` 枚举（本次扩展了 6 个物理量类型）**：")
    out.append("")
    out.append("| 值 | 含义 | 典型参数 |")
    out.append("| --- | --- | --- |")
    type_desc = {
        "VIBRATION": "振动（加速度/速度/RMS）", "TEMPERATURE": "温度", "CURRENT": "电流",
        "SPEED": "转速", "HUMIDITY": "湿度", "SWITCH": "开关量/计数", "POWER": "功率",
        "LIGHT": "光强/亮度/透光率（新增）", "POSITION": "位置/位移/角度偏差（新增）",
        "PRESSURE": "压力/力/扭矩（新增）", "VOLTAGE": "电压/电学量（新增）",
        "TIME": "时间类（曝光时间/重涂时间等，新增）", "VISCOSITY": "黏度（新增）",
    }
    for t in P.SENSOR_TYPES:
        examples = []
        for fam in fams.values():
            for p in fam.params:
                if p.sensor_type == t and len(examples) < 2:
                    examples.append(f"`{p.code}`")
        out.append(f"| `{t}` | {type_desc.get(t, '')} | {'、'.join(examples) or '—'} |")
    out.append("")
    out.append("## 4. 与同事修订版的差异（为什么不是照搬）")
    out.append("")
    out.append("| 项 | 同事版 | 本版处理 |")
    out.append("| --- | --- | --- |")
    out.append("| 参数清单形态 | 一份 398 行 Markdown | **结构化数据（`paramspec.py`）**，同时生成 SQL 与本文档，不会漂移 |")
    out.append("| 人工统计指标 | 与传感器参数混列 | 用 `measurable=False` 显式区分，**不进测点表**、只进文档 |")
    out.append("| 工况参数 | 标注为 A 类 | 结构化 `degrades=False`，并加**单元测试**保证协变量不参与退化判定 |")
    out.append("| sensor_type | 无（走自有模型） | 映射到本项目 `phm_sensor.sensor_type`，并把缺的 6 类物理量补进枚举 |")
    out.append("| 测点编码 | 无 | 自动生成 `SLA-UV_INTENSITY_MW-01` 形式，带唯一性测试 |")
    out.append("")
    out.append("## 5. 自检")
    out.append("")
    out.append("```powershell")
    out.append("cd <PHM>")
    out.append("python tools/gen_param_artifacts.py --check   # 文档/SQL 是否与参数库一致")
    out.append("python tools/sql_check.py yudao\\sql\\*.sql     # 种子 SQL 静态校验")
    out.append("cd algo && python -m unittest tests.test_degradation   # 参数库 + 退化算法 31 项测试")
    out.append("```")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args()

    problems = P.check_catalog()
    if problems:
        print("[FAIL] 参数库自检未通过:")
        for p in problems:
            print("  !!", p)
        return 1

    sql, doc = build_sql(), build_doc()
    if args.check:
        bad = 0
        for path, content in ((SQL_PATH, sql), (DOC_PATH, doc)):
            if not path.exists():
                print(f"[FAIL] 缺少 {path.relative_to(ROOT)}（请运行 tools/gen_param_artifacts.py）")
                bad += 1
            elif path.read_text(encoding="utf-8") != content:
                print(f"[FAIL] {path.relative_to(ROOT)} 与参数库不一致（请重新生成）")
                bad += 1
        n_rows = sum(1 for line in sql.splitlines() if line.startswith("  ("))
        print(f"参数库: 4 个设备族 / {sum(len(f.params) for f in P.families().values())} 个参数定义")
        print(f"派生产物: SQL {n_rows} 行测点 / 文档 {len(doc.splitlines())} 行")
        print("[RESULT]", "PASS" if not bad else "FAIL")
        return 0 if not bad else 1

    SQL_PATH.write_text(sql, encoding="utf-8")
    DOC_PATH.write_text(doc, encoding="utf-8")
    n_rows = sum(1 for line in sql.splitlines() if line.startswith("  ("))
    print(f"[ok] {SQL_PATH.relative_to(ROOT)}  ({n_rows} 行测点)")
    print(f"[ok] {DOC_PATH.relative_to(ROOT)}  ({len(doc.splitlines())} 行)")
    print("[RESULT] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
