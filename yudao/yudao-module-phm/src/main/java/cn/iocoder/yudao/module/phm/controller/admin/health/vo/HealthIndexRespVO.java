package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

/**
 * 管理后台 - PHM 健康评分 Response VO
 *
 * <p>字段与契约 {@code docs/05-API契约.md} 第 2 节逐字一致，直接驱动前端「设备健康评分」弹窗。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康评分 Response VO")
@Data
public class HealthIndexRespVO {

    @Schema(description = "主键", example = "99")
    private Long id;

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "设备编码", example = "SLA")
    private String deviceCode;

    @Schema(description = "设备名称", example = "光固化3D打印机")
    private String deviceName;

    @Schema(description = "设备型号", example = "AsterRay")
    private String deviceModel;

    @Schema(description = "使用部门名称", example = "总部")
    private String deptName;

    @Schema(description = "生命周期阶段名", example = "使用")
    private String lifecycleStageName;

    @Schema(description = "计算时间", example = "2026-10-14 09:52:00")
    private LocalDateTime calcTime;

    @Schema(description = "健康指数 0-100", example = "82.4")
    private Double hiScore;

    @Schema(description = "健康等级：1优 2良 3中 4差 5故障", example = "2")
    private Integer healthLevel;

    @Schema(description = "健康等级名", example = "良")
    private String healthLevelName;

    @Schema(description = "退化阶段：NORMAL 平稳 / DEGRADING 退化 / CRITICAL 临界", example = "NORMAL")
    private String degradationStage;

    @Schema(description = "评估方法：ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION | FUZZY",
            example = "COMBINED_WEIGHT")
    private String method;

    @Schema(description = "模型/规则版本", example = "hi-combined-v1")
    private String modelVersion;

    @Schema(description = "维度得分，前端雷达图")
    private List<SubScoreVO> subScores;

    @Schema(description = "主要扣分项，前端高亮")
    private List<TopFactorVO> topFactors;

    @Schema(description = "特征快照")
    private Map<String, Object> featureSnapshot;

    @Schema(description = "退化特征单调性 0-1", example = "0.71")
    private Double monotonicity;

    @Schema(description = "退化特征趋势性 0-1", example = "0.68")
    private Double trendability;

    @Schema(description = "退化特征鲁棒性 0-1", example = "0.92")
    private Double robustness;

    @Schema(description = "数据窗口起", example = "2026-04-14 00:00:00")
    private LocalDateTime windowStart;

    @Schema(description = "数据窗口止", example = "2026-10-14 00:00:00")
    private LocalDateTime windowEnd;

}
