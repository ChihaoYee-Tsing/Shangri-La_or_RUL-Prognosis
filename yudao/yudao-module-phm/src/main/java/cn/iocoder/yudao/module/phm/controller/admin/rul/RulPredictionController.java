package cn.iocoder.yudao.module.phm.controller.admin.rul;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulCurveVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictionRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulTrendVO;
import cn.iocoder.yudao.module.phm.service.rul.RulPredictionService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 剩余寿命预测。
 *
 * <p>接口路径与权限标识严格遵循 {@code docs/05-API契约.md} §3。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 剩余寿命预测")
@RestController
@RequestMapping("/phm/rul")
@Validated
public class RulPredictionController {

    @Resource
    private RulPredictionService rulPredictionService;

    @GetMapping("/page")
    @Operation(summary = "获得剩余寿命预测分页")
    @PreAuthorize("@ss.hasPermission('phm:rul:query')")
    public CommonResult<PageResult<RulPredictionRespVO>> getRulPage(@Valid RulPageReqVO pageReqVO) {
        return success(rulPredictionService.getRulPage(pageReqVO));
    }

    @GetMapping("/latest")
    @Operation(summary = "获得设备最新一次寿命预测")
    @Parameter(name = "deviceId", description = "设备ID", required = true, example = "1")
    @PreAuthorize("@ss.hasPermission('phm:rul:query')")
    public CommonResult<RulPredictionRespVO> getLatestRul(@RequestParam("deviceId") Long deviceId) {
        // 无记录返回 data = null（契约 §2/§3 的口径）
        return success(rulPredictionService.getLatestPrediction(deviceId));
    }

    @GetMapping("/trend")
    @Operation(summary = "获得剩余寿命趋势")
    @Parameter(name = "deviceId", description = "设备ID", required = true, example = "1")
    @Parameter(name = "limit", description = "条数", example = "30")
    @PreAuthorize("@ss.hasPermission('phm:rul:query')")
    public CommonResult<List<RulTrendVO>> getRulTrend(@RequestParam("deviceId") Long deviceId,
                                                      @RequestParam(value = "limit", required = false,
                                                              defaultValue = "30") Integer limit) {
        return success(rulPredictionService.getRulTrend(deviceId, limit));
    }

    @PostMapping("/predict")
    @Operation(summary = "执行剩余寿命预测")
    @PreAuthorize("@ss.hasPermission('phm:rul:predict')")
    public CommonResult<RulPredictionRespVO> predictRul(@Valid @RequestBody RulPredictReqVO reqVO) {
        return success(rulPredictionService.predict(reqVO));
    }

    @GetMapping("/curve")
    @Operation(summary = "获得退化轨迹与预测分布曲线")
    @Parameter(name = "deviceId", description = "设备ID", required = true, example = "1")
    @Parameter(name = "modelCode", description = "模型编码", example = "wiener-nl-sla-v2")
    @PreAuthorize("@ss.hasPermission('phm:rul:query')")
    public CommonResult<RulCurveVO> getRulCurve(@RequestParam("deviceId") Long deviceId,
                                                @RequestParam(value = "modelCode", required = false)
                                                String modelCode) {
        return success(rulPredictionService.getRulCurve(deviceId, modelCode));
    }

}
