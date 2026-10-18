package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;
import java.util.Map;

/**
 * 退化序列 —— 低频设备与 C-MAPSS 共用的统一格式
 *
 * <pre>
 * { "unit": "DAY", "t": [0,1,2,3], "x": [0.10,0.12,0.14,0.16],
 *   "features": {"rms": [...], "temp": [...]}, "eventFlags": [0,0,1,0] }
 * </pre>
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoSeriesDTO {

    /**
     * 时间单位：DAY | HOUR | CYCLE
     */
    private String unit;
    /**
     * 时间轴
     */
    private List<Double> t;
    /**
     * 主退化指标序列（与 {@link #t} 一一对应）
     */
    private List<Double> x;
    /**
     * 多通道特征，如 {@code {"rms":[...],"temp":[...]}}
     */
    private Map<String, List<Double>> features;
    /**
     * 事件标记（1 表示故障 / 维修事件发生），与 {@link #t} 一一对应
     */
    private List<Integer> eventFlags;

}
