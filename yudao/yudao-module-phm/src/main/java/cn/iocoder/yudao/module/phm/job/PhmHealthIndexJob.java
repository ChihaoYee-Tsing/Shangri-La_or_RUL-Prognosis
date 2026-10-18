package cn.iocoder.yudao.module.phm.job;

import cn.iocoder.yudao.framework.quartz.core.handler.JobHandler;
import cn.iocoder.yudao.framework.tenant.core.job.TenantJob;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthCalcReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import cn.iocoder.yudao.module.phm.service.health.HealthIndexService;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * PHM 健康评分定时任务：遍历启用中的设备，逐台计算健康指数并落库。
 *
 * <h2>两种接入方式（二选一，互不影响）</h2>
 * <ol>
 *   <li><b>yudao 定时任务框架（默认启用，推荐）</b>：实现 {@link JobHandler}，
 *       在系统管理-定时任务页面（{@code infra_job}）配置
 *       {@code handlerName = phmHealthIndexJob}、cron 例如 {@code 0 0 2 * * ?}（每天 02:00）。
 *       {@code @TenantJob} 会为每个租户各执行一次，并在执行前设置好租户上下文；</li>
 *   <li><b>Spring 原生调度（可选，默认关闭）</b>：不在此处标注 {@code @Scheduled}
 *       —— 否则在未开启 {@code @EnableScheduling} 的环境会因 {@code ScheduledAnnotationBeanPostProcessor}
 *       缺失而静默不生效、且需要额外引入 {@code spring-context} 的调度线程池配置。
 *       如需使用，请新建一个独立类（或在启动类开启 {@code @EnableScheduling} 后解开下方注释）：
 *       <pre>{@code
 *       @Component
 *       @ConditionalOnProperty(name = "phm.job.enabled", havingValue = "true")
 *       public class PhmHealthIndexSpringJob {
 *           @Resource private PhmHealthIndexJob job;
 *           @Scheduled(cron = "${phm.job.health-index-cron:0 0 2 * * ?}")
 *           public void run() { job.execute(""); }
 *       }
 *       }</pre></li>
 * </ol>
 * 两种方式最终都调用 {@link #execute()}，单设备异常被隔离，不影响整体。
 *
 * <p><b>论文/规范依据</b>：健康指数计算口径见 {@code docs/06} 第 5 节
 * （熵权法 Shannon 信息熵、AHP Saaty 1980、马氏距离 Mahalanobis 1936、模糊综合评判 Zadeh）。
 *
 * @author PHM
 */
@Slf4j
@Component
public class PhmHealthIndexJob implements JobHandler {

    /** yudao 定时任务 handler 名称（与系统管理-定时任务配置一致） */
    public static final String HANDLER_NAME = "phmHealthIndexJob";

    @Resource
    private DeviceService deviceService;

    @Resource
    private HealthIndexService healthIndexService;

    /**
     * yudao 定时任务入口（{@code @TenantJob} 表示按租户逐一执行）。
     *
     * @param param 任务参数（本任务不使用，可传空串）
     * @return 执行结果摘要
     */
    @Override
    @TenantJob
    public String execute(String param) {
        int success = execute();
        return String.format("健康评分计算完成，成功 %d 台", success);
    }

    /**
     * 实际执行逻辑：遍历启用中的设备，逐台算分。
     *
     * @return 成功计算的设备台数
     */
    public int execute() {
        List<DeviceDO> devices = deviceService.getEnabledDeviceList();
        if (devices == null || devices.isEmpty()) {
            log.info("[execute][没有启用中的设备，跳过健康评分]");
            return 0;
        }
        int success = 0;
        int failed = 0;
        for (DeviceDO device : devices) {
            try {
                HealthCalcReqVO reqVO = new HealthCalcReqVO();
                reqVO.setDeviceId(device.getId());
                reqVO.setSave(Boolean.TRUE);
                healthIndexService.calculateHealthIndex(reqVO);
                success++;
            } catch (Exception ex) {
                // 单设备异常隔离：数据缺失/评分异常不影响其余设备
                failed++;
                log.warn("[execute][设备({}/{})健康评分失败：{}]",
                        device.getId(), device.getDeviceName(), ex.getMessage());
            }
        }
        log.info("[execute][PHM 健康评分完成，成功 {}/{} 台，失败 {} 台]", success, devices.size(), failed);
        return success;
    }

}
