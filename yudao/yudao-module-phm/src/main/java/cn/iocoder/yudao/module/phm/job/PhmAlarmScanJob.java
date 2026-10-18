package cn.iocoder.yudao.module.phm.job;

import cn.iocoder.yudao.framework.quartz.core.handler.JobHandler;
import cn.iocoder.yudao.framework.tenant.core.job.TenantJob;
import cn.iocoder.yudao.module.phm.service.alarm.PhmAlarmService;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

/**
 * PHM 健康告警扫描定时任务：遍历启用中的设备，按规则触发并落库告警。
 *
 * <h2>规则清单</h2>
 * <ul>
 *   <li>{@code HI_LOW}：{@code hiScore < 60}（与 {@code phm_rule.rul_threshold} 默认值一致）；</li>
 *   <li>{@code HI_DROP}：相邻两次评分下降 ≥ 10 分；</li>
 *   <li>{@code RUL_SHORT}：{@code rulValue < 90} 天；</li>
 *   <li>{@code TREND_ABNORMAL}：连续 5 次 HI 单调下降且斜率 &lt; -0.05 分/天。</li>
 * </ul>
 * 同一设备同一类型 24 小时内去重（见 {@code PhmAlarmServiceImpl#triggerAlarm}）。
 *
 * <h2>执行顺序建议</h2>
 * 本任务依赖健康评分与 RUL 预测结果，应配置在 {@link PhmHealthIndexJob}、
 * {@link PhmRulPredictJob} <b>之后</b>，例如 {@code 0 0 3 * * ?}。
 *
 * <h2>两种接入方式（二选一）</h2>
 * 与 {@link PhmHealthIndexJob} 相同：
 * <ol>
 *   <li>yudao {@link JobHandler}（默认启用）：系统管理-定时任务配置 {@code handlerName = phmAlarmScanJob}；</li>
 *   <li>Spring {@code @Scheduled}（可选，默认关闭）：新建独立类并在启动类开启 {@code @EnableScheduling}，
 *       例如
 *       <pre>{@code
 *       @Component
 *       @ConditionalOnProperty(name = "phm.job.enabled", havingValue = "true")
 *       public class PhmAlarmScanSpringJob {
 *           @Resource private PhmAlarmScanJob job;
 *           @Scheduled(cron = "${phm.job.alarm-scan-cron:0 0 3 * * ?}")
 *           public void run() { job.execute(""); }
 *       }
 *       }</pre></li>
 * </ol>
 *
 * @author PHM
 */
@Slf4j
@Component
public class PhmAlarmScanJob implements JobHandler {

    /** yudao 定时任务 handler 名称（与系统管理-定时任务配置一致） */
    public static final String HANDLER_NAME = "phmAlarmScanJob";

    @Resource
    private PhmAlarmService phmAlarmService;

    /**
     * yudao 定时任务入口。
     *
     * @param param 任务参数（本任务不使用）
     * @return 执行结果摘要
     */
    @Override
    @TenantJob
    public String execute(String param) {
        int count = phmAlarmService.scanAndAlarm();
        return String.format("告警扫描完成，新增告警 %d 条", count);
    }

}
