"""PHM —— 设备健康度评估与剩余寿命预测算法包.

本包只依赖 numpy（不依赖 scipy / pytorch / sklearn），以保证在离线环境可运行。
所有模型均给出论文出处与公式推导，见各模块 docstring。

模块地图::

    phm.metrics        评价指标（RMSE/MAE/NASA PHM08 Score/PICP/单调性等）
    phm.simulate       C-MAPSS 兼容的仿真数据 + 实验室低频事件数据生成
    phm.dataio         C-MAPSS / CSV / JSON 数据读取与统一序列结构
    phm.features       时域/频域退化特征提取与特征筛选（Mon/Tre/Rob 准则）
    phm.health_index   健康指数构建（熵权/AHP/组合赋权/马氏距离/PCA/模糊综合 + 低频维度评分）
    phm.reliability    威布尔可靠性、MTBF、可用度（低频事件数据）
    phm.models.wiener          Wiener 过程 + 首达时间 RUL 分布（含随机效应 EM）
    phm.models.particle_filter 粒子滤波在线状态更新与 RUL 分布
    phm.models.similarity      相似度匹配（DTW / 欧氏）RUL
    phm.models.nn_numpy        numpy 手写 CNN / LSTM / CNN-LSTM + 分位数回归
    phm.train          训练与评测流水线（CLI）
    phm.serve          算法推理 HTTP 服务（stdlib，无第三方依赖）
"""

__version__ = "0.1.0"

from phm import metrics  # noqa: F401

__all__ = ["metrics", "__version__"]
