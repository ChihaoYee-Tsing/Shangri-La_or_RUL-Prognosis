"""退化建模与 RUL 预测模型集合.

- :mod:`phm.models.wiener`          Wiener 过程（含随机效应 EM + 首达时间 RUL 分布）
- :mod:`phm.models.particle_filter` 粒子滤波（SIR）在线状态更新
- :mod:`phm.models.similarity`      相似度匹配（DTW / 欧氏）
- :mod:`phm.models.nn_numpy`        numpy 手写 CNN / LSTM / CNN-LSTM + 分位数回归
"""
