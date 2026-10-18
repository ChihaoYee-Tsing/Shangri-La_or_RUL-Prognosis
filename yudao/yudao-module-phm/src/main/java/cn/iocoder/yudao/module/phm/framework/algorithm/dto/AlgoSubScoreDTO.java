package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 维度得分 —— 算法服务出参子项（前端雷达图数据）
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoSubScoreDTO {

    /**
     * 维度键：run | maint | fault | env | perf
     */
    private String key;
    /**
     * 维度中文名，如「运行状态」
     */
    private String name;
    /**
     * 维度得分 0-100
     */
    private Double score;
    /**
     * 维度权重，合计为 1
     */
    private Double weight;
    /**
     * 维度说明，如「累计运行 4320h / 设计 20000h」
     */
    private String detail;

}
