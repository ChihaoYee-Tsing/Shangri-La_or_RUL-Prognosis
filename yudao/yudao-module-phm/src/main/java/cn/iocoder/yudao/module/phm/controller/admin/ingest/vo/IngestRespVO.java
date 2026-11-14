package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 数据接入结果 Response VO
 *
 * <p>对应契约 §6 {@code POST /admin-api/phm/ingest/measurement} 的返回 {@code {accepted, rejected}}。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 数据接入结果 Response VO")
@Data
public class IngestRespVO {

    @Schema(description = "成功写入条数", example = "98")
    private Integer accepted = 0;

    @Schema(description = "重复重传条数（已保存，本次未写入）", example = "0")
    private Integer duplicates = 0;

    public void addDuplicate() {
        duplicates++;
    }

    @Schema(description = "被拒绝条数（校验失败/测点不存在/写库异常）", example = "2")
    private Integer rejected = 0;

    @Schema(description = "拒绝原因摘要（最多保留前 10 条，便于边缘网关排查）")
    private String reason;

    /**
     * 累加成功条数
     */
    public void addAccepted() {
        this.accepted = (this.accepted == null ? 0 : this.accepted) + 1;
    }

    /**
     * 累加拒绝条数并记录原因
     *
     * @param message 拒绝原因
     */
    public void addRejected(String message) {
        this.rejected = (this.rejected == null ? 0 : this.rejected) + 1;
        if (message == null || message.isBlank()) {
            return;
        }
        if (this.reason == null || this.reason.isBlank()) {
            this.reason = message;
            return;
        }
        // 摘要最多保留 10 段，避免响应体过大
        long segments = this.reason.chars().filter(ch -> ch == '|').count() + 1;
        if (segments < 10) {
            this.reason = this.reason + " | " + message;
        }
    }

}
