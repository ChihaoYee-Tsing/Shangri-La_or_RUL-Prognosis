package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 主要扣分项 —— 算法服务出参子项（前端高亮）
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoTopFactorDTO {

    /**
     * 扣分项名称，如「故障频次」
     */
    private String name;
    /**
     * 加权扣分贡献（负值），如 -12.5
     */
    private Double contribution;
    /**
     * 中文维护建议
     */
    private String suggestion;

}
