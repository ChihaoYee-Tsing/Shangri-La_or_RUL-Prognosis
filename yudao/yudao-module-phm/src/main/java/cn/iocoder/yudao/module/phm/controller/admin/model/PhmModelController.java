package cn.iocoder.yudao.module.phm.controller.admin.model;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelMetricsRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelSaveReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainStatusRespVO;
import cn.iocoder.yudao.module.phm.service.model.PhmModelService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 模型管理。
 *
 * <p>接口路径与权限标识严格遵循 {@code docs/05-API契约.md} §4。
 *
 * <p><b>HTTP 方法说明</b>：契约 §4 把 create/update/delete 写在同一行且都标注 POST，
 * 但 yudao 规范（{@code docs/06} 第 4 节第 4 条 + 前端 request 封装）要求
 * create=POST、update=PUT、delete=DELETE，故此处按 yudao 规范落地，
 * <b>路径逐字一致</b>（{@code /phm/model/update}、{@code /phm/model/delete?id=}）。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 模型管理")
@RestController
@RequestMapping("/phm/model")
@Validated
public class PhmModelController {

    @Resource
    private PhmModelService phmModelService;

    @GetMapping("/page")
    @Operation(summary = "获得模型分页")
    @PreAuthorize("@ss.hasPermission('phm:model:query')")
    public CommonResult<PageResult<ModelRespVO>> getModelPage(@Valid ModelPageReqVO pageReqVO) {
        return success(phmModelService.getModelPage(pageReqVO));
    }

    @GetMapping("/get")
    @Operation(summary = "获得模型详情")
    @Parameter(name = "id", description = "模型主键", required = true, example = "7")
    @PreAuthorize("@ss.hasPermission('phm:model:query')")
    public CommonResult<ModelRespVO> getModel(@RequestParam("id") Long id) {
        return success(phmModelService.getModelRespVO(id));
    }

    @PostMapping("/create")
    @Operation(summary = "创建模型")
    @PreAuthorize("@ss.hasPermission('phm:model:train')")
    public CommonResult<Long> createModel(@Valid @RequestBody ModelSaveReqVO reqVO) {
        return success(phmModelService.createModel(reqVO));
    }

    @PutMapping("/update")
    @Operation(summary = "更新模型")
    @PreAuthorize("@ss.hasPermission('phm:model:train')")
    public CommonResult<Boolean> updateModel(@Valid @RequestBody ModelSaveReqVO reqVO) {
        phmModelService.updateModel(reqVO);
        return success(true);
    }

    @DeleteMapping("/delete")
    @Operation(summary = "删除模型")
    @Parameter(name = "id", description = "模型主键", required = true, example = "7")
    @PreAuthorize("@ss.hasPermission('phm:model:train')")
    public CommonResult<Boolean> deleteModel(@RequestParam("id") Long id) {
        phmModelService.deleteModel(id);
        return success(true);
    }

    @PostMapping("/train")
    @Operation(summary = "训练模型（异步，返回 taskId）")
    @PreAuthorize("@ss.hasPermission('phm:model:train')")
    public CommonResult<ModelTrainRespVO> trainModel(@Valid @RequestBody ModelTrainReqVO reqVO) {
        return success(phmModelService.trainModel(reqVO));
    }

    @GetMapping("/train-status")
    @Operation(summary = "查询模型训练进度")
    @Parameter(name = "taskId", description = "训练任务ID", required = true, example = "task-20261014-0001")
    @PreAuthorize("@ss.hasPermission('phm:model:query')")
    public CommonResult<ModelTrainStatusRespVO> getTrainStatus(@RequestParam("taskId") String taskId) {
        return success(phmModelService.getTrainStatus(taskId));
    }

    @PutMapping("/publish")
    @Operation(summary = "发布模型（成为该设备类别默认模型）")
    @Parameter(name = "id", description = "模型主键", required = true, example = "7")
    @PreAuthorize("@ss.hasPermission('phm:model:publish')")
    public CommonResult<Boolean> publishModel(@RequestParam("id") Long id) {
        return success(phmModelService.publishModel(id));
    }

    @PutMapping("/offline")
    @Operation(summary = "下线模型")
    @Parameter(name = "id", description = "模型主键", required = true, example = "7")
    @PreAuthorize("@ss.hasPermission('phm:model:offline')")
    public CommonResult<Boolean> offlineModel(@RequestParam("id") Long id) {
        return success(phmModelService.offlineModel(id));
    }

    @GetMapping("/metrics")
    @Operation(summary = "获得模型指标")
    @Parameter(name = "id", description = "模型主键", required = true, example = "7")
    @PreAuthorize("@ss.hasPermission('phm:model:query')")
    public CommonResult<ModelMetricsRespVO> getModelMetrics(@RequestParam("id") Long id) {
        return success(phmModelService.getModelMetrics(id));
    }

}
