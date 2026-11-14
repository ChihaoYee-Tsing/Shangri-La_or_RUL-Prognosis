package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import lombok.Data;
import tools.jackson.databind.annotation.JsonDeserialize;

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
    @Size(max = 1000, message = "每批最多 1000 条测量")
    private List<Item> items;

    /**
     * 单条测量数据。
     *
     * <p>定位测点：{@code sensorId} 优先，其次 {@code sensorCode}；测点必须属于该设备。
     * 单条字段缺失由接入服务记录，避免拒绝同批其他有效数据。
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
        @JsonDeserialize(using = IngestTimeDeserializer.class)
        private LocalDateTime ts;

        @Schema(description = "指标键，如 rms/kurtosis/temp/current", example = "rms")
        private String metricKey;

        @Schema(description = "测量值", requiredMode = Schema.RequiredMode.REQUIRED, example = "0.412")
        private Double value;

        @Schema(description = "质量：1有效 0无效 2可疑（缺省按 1 处理）", example = "1")
        private Integer quality;

    }

}
