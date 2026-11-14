package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

/**
 * PHM 数据集登记 DO
 *
 * 对应表 {@code phm_dataset}（见 {@code yudao/sql/phm_schema.sql} 第 12 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_dataset")
@KeySequence("phm_dataset_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class DatasetDO extends TenantBaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;

    /**
     * 数据集编码，如 C-MAPSS-FD001 / PRONOSTIA / XJTU-SY / LAB-LOWFREQ（{@code dataset_code}）
     */
    private String datasetCode;

    /**
     * 数据集名称（{@code dataset_name}）
     */
    private String datasetName;

    /**
     * 数据来源：NASA|FEMTO|XJTU|FIELD|SYNTHETIC（{@code source}）
     */
    private String source;

    /**
     * 适用设备类别（{@code device_category}）
     */
    private String deviceCategory;

    /**
     * 寿命单位：CYCLE|HOUR|DAY（{@code unit}）
     */
    private String unit;

    /**
     * 通道数（{@code channel_count}）
     */
    private Integer channelCount;

    /**
     * 样本/单元数（{@code unit_count}）
     */
    private Integer unitCount;

    /**
     * 存储路径（{@code storage_path}）
     */
    private String storagePath;

    /**
     * 下载地址（{@code download_url}）
     */
    private String downloadUrl;

    /**
     * 描述（{@code description}）
     */
    private String description;

}
