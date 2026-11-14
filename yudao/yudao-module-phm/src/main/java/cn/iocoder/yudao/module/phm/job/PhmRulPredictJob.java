package cn.iocoder.yudao.module.phm.job;

import cn.iocoder.yudao.framework.quartz.core.handler.JobHandler;
import cn.iocoder.yudao.framework.tenant.core.job.TenantJob;
import cn.iocoder.yudao.module.phm.service.rul.RulPredictionService;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

/**
 * PHM 剩余寿命预测定时任务：遍历启用中的设备，逐台预测 RUL 并落库。
 *
 * <h2>执行顺序建议</h2>
 * 本任务依赖 {@code phm_health_index} 的最新评分（退化序列来源），
 * 因此应配置在 {@link PhmHealthIndexJob} <b>之后</b>执行，
 * 例如健康评分 {@code 0 0 2 * * ?}、寿命预测 {@code 0 30 2 * * ?}。
 *
 * <h2>两种接入方式（二选一）</h2>
 * 与 {@link PhmHealthIndexJob} 相同：
 * <ol>
 *   <li>yudao {@link JobHandler}（默认启用）：系统管理-定时任务配置 {@code handlerName = phmRulPredictJob}；</li>
 *   <li>Spring {@code @Scheduled}（可选，默认关闭）：新建独立类并在启动类开启 {@code @EnableScheduling}，
 *       例如
 *       <pre>{@code
 *       @Component
 *       @ConditionalOnProperty(name = "phm.job.enabled", havingValue = "true")
 *       public class PhmRulPredictSpringJob {
 *           @Resource private PhmRulPredictJob job;
 *           @Scheduled(cron = "${phm.job.rul-predict-cron:0 30 2 * * ?}")
 *           public void run() { job.execute(""); }
 *       }
 *       }</pre>
 *       不在本类上直接标注 {@code @Scheduled}，避免未开启调度时静默不生效导致误判。</li>
 * </ol>
 *
 * @author PHM
 */
@Slf4j
@Component
public class PhmRulPredictJob implements JobHandler {

    /** yudao 定时任务 handler 名称（与系统管理-定时任务配置一致） */
    public static final String HANDLER_NAME = "phmRulPredictJob";

    @Resource
    private RulPredictionService rulPredictionService;

    /**
     * yudao 定时任务入口。
     *
     * @param param 任务参数（本任务不使用）
     * @return 执行结果摘要
     */
    @Override
    @TenantJob
    public String execute(String param) {
        int success = rulPredictionService.predictAllEnabledDevices();
        return String.format("剩余寿命预测完成，成功 %d 台", success);
    }

}
