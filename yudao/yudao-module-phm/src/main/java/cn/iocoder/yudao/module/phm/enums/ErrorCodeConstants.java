package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.exception.ErrorCode;

/**
 * PHM 模块错误码常量，占用 1_050_000_000 段
 *
 * <p>错误码规则（yudao 规范）：{@code 1_050_000_000 + 业务序号}，
 * 其中 {@code 1} 表示业务异常、{@code 050} 为 PHM 模块编号。
 * 类名与常量名由 {@code docs/06-代码规范与包结构.md} 第 3 节锁定，禁止改名。
 *
 * @author PHM
 */
public interface ErrorCodeConstants {

    // ========== 设备 / 测点 1_050_000_001 ~ 1_050_000_009 ==========
    ErrorCode DEVICE_NOT_EXISTS = new ErrorCode(1_050_000_001, "设备不存在");
    ErrorCode DEVICE_CODE_DUPLICATE = new ErrorCode(1_050_000_002, "设备编码已存在");
    ErrorCode SENSOR_NOT_EXISTS = new ErrorCode(1_050_000_003, "测点不存在");
    ErrorCode INGEST_INVALID = new ErrorCode(1_050_000_004, "接入数据非法：{}");

    // ========== 健康评分 1_050_000_010 ~ 1_050_000_019 ==========
    ErrorCode HEALTH_INDEX_NOT_EXISTS = new ErrorCode(1_050_000_010, "健康评分记录不存在");
    ErrorCode HEALTH_INDEX_NO_DATA = new ErrorCode(1_050_000_011, "设备缺少可用运行/维保/故障数据，无法评分");

    // ========== 剩余寿命 RUL 1_050_000_020 ~ 1_050_000_029 ==========
    ErrorCode RUL_NOT_EXISTS = new ErrorCode(1_050_000_020, "寿命预测记录不存在");
    ErrorCode RUL_DATA_INSUFFICIENT = new ErrorCode(1_050_000_021, "退化序列长度不足，无法预测剩余寿命");

    // ========== 模型 1_050_000_030 ~ 1_050_000_039 ==========
    ErrorCode MODEL_NOT_EXISTS = new ErrorCode(1_050_000_030, "模型不存在");
    ErrorCode MODEL_CODE_DUPLICATE = new ErrorCode(1_050_000_031, "模型编码+版本已存在");
    ErrorCode MODEL_NOT_PUBLISHED = new ErrorCode(1_050_000_032, "模型未发布，无法用于预测");

    // ========== 规则 1_050_000_040 ~ 1_050_000_049 ==========
    ErrorCode RULE_NOT_EXISTS = new ErrorCode(1_050_000_040, "评分规则不存在");

    // ========== 算法服务 1_050_000_050 ~ 1_050_000_059 ==========
    ErrorCode ALGORITHM_SERVICE_ERROR = new ErrorCode(1_050_000_050, "算法服务调用失败");
    ErrorCode ALGORITHM_TRAIN_FAILED = new ErrorCode(1_050_000_051, "模型训练失败");

    // ========== 告警 1_050_000_060 ~ 1_050_000_069 ==========
    ErrorCode ALARM_NOT_EXISTS = new ErrorCode(1_050_000_060, "告警不存在");

    // ========== 数据集 1_050_000_070 ~ 1_050_000_079 ==========
    ErrorCode DATASET_NOT_EXISTS = new ErrorCode(1_050_000_070, "数据集不存在");

}
