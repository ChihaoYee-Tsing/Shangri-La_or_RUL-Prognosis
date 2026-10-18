package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 测量数据批量接入 Request VO
 *
 * <p>对应契约 §6 {@code POST /admin-api/phm/ingest/measurement}：
 * {@code {deviceId, items:[{sensorId|sensorCode, ts, metricKey, value, quality}]}} → {@code {accepted, rejected}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 测量数据批量接入 Request VO")
@Data
public class MeasurementIngestReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "测量数据项列表", requiredMode = Schema.RequiredMode.REQUIRED)
    @NotEmpty(message = "测量数据不能为空")
    @Valid
    private List<Item> items;

    /**
     * 单条测量数据。
     *
     * <p>定位测点：{@code sensorId} 优先，其次 {@code sensorCode}；两者都为空时仅按
     * {@code metricKey} 落库（{@code phm_sensor} 允许为空，见建表脚本第 3 节）。
     */
    @Schema(description = "管理后台 - PHM 单条测量数据")
    @Data
    public static class Item {

        @Schema(description = "测点ID（与 sensorCode 二选一）", example = "11")
        private Long sensorId;

        @Schema(description = "测点编码（与 sensorId 二选一）", example = "SLA-VIB-01")
        private String sensorCode;

        @Schema(description = "采样时间", requiredMode = Schema.RequiredMode.REQUIRED,
                example = "2026-10-14 09:52:00")
        @NotNull(message = "采样时间不能为空")
        private LocalDateTime ts;

        @Schema(description = "指标键，如 rms/kurtosis/temp/current", example = "rms")
        private String metricKey;

        @Schema(description = "测量值", requiredMode = Schema.RequiredMode.REQUIRED, example = "0.412")
        @NotNull(message = "测量值不能为空")
        private Double value;

        @Schema(description = "质量：1有效 0无效 2可疑（缺省按 1 处理）", example = "1")
        private Integer quality;

    }

}
