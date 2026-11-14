# Notes B — 深度学习 RUL 预测与基准数据集/评价指标（可核验文献笔记）

> **核验约定**（本文档严格遵守）
> - ✅ **全文可访问**：我实际抓取到了正文（arXiv HTML / ar5iv / NASA 页面 / 官方仓库 README / Crossref 元数据）。
> - 🟡 **仅见摘要**：只抓到标题+摘要或 Crossref 元数据，**定量数字未核实**，凡此类均标注 `未核实`。
> - ⛔ **不可访问**：抓取失败（403/付费墙/PDF 无法解析），只保留我能核验的元数据。
> - **凡未亲自在正文中读到的数值，一律不写具体数字**；跨论文引用的数字明确标注"转引自"。
> - 本会话沙箱内 `Invoke-WebRequest` / `curl` 全部失败（TLS: `SEC_E_NO_CREDENTIALS`），**PDF 均无法解析**，因此大量期刊论文只能核验到 Crossref 元数据。
> - 检索/核验时间：本次会话。所有链接为当时实际访问过的 URL。

---

## 0. 快速结论

| 维度 | 推荐 |
|---|---|
| 主干网络 | ① **1D Deep CNN**（Li 2018 风格，简单稳健）② **BiLSTM + 注意力** ③ **Transformer / DAST 双轴自注意力** |
| 不确定性 | **Deep Ensembles（m=5，随机初始化+shuffle）+ 分位数回归输出区间**，用 PICP/MPIW 验收 |
| 数据 | **C-MAPSS FD001–FD004**（主基准）+ **N-CMAPSS**（新、真实飞行工况）+ **XJTU-SY / FEMTO-ST**（轴承） |
| 指标 | **RMSE + NASA PHM08 非对称 Score**（必备）+ PICP/MPIW（做区间时）+ α-λ 精度（做早期预警时） |

---

## 1. 经典深度学习 RUL 模型

### 1.1 Li, Ding & Sun 2018 — Deep CNN（经典必引）

- **Remaining useful life estimation in prognostics using deep convolution neural networks** — Xiang Li, Qian Ding, Jian-Qiao Sun | *Reliability Engineering & System Safety*, Vol. 172, pp. 1–11, 2018 (published print 2018-04) | DOI: [10.1016/j.ress.2017.11.021](https://doi.org/10.1016/j.ress.2017.11.021)
  - **核验状态**：✅ **元数据全文核验**（Crossref API 返回：title/作者/卷期页/被引 1666 次）。
  - **网络结构**：论文提出用**多层 CNN 直接在原始多传感器时间序列上做 RUL 回归**（"deep CNN"，无需手工特征与显式 RUL 标签构造）。**具体的卷积层数、卷积核尺寸、窗口长度、损失函数细节：未核实**（Elsevier 付费墙 + 本沙箱无法下载 PDF，仅见摘要与题录）。⚠️ 网上流传的"30 周期窗口 / 两层卷积"等具体超参我在本次核验中**未能从原文确认**，请勿直接引用为原文结论；下文 1.1b 给出可核验的替代来源。
  - **数据集**：NASA C-MAPSS（FD001–FD004）。
  - **结果**：**未核实**（未读到原文表格）。
  - **可核验性**：⛔ 仅 Crossref 元数据 + 摘要；正文不可访问。

#### 1.1b 可核验的 C-MAPSS 基线数值（用作对照锚点）

- **Remaining Useful Life Estimation for Turbofan Engines: A Comparative Study of Classical, CNN, and LSTM Approaches** — Galchar Samarthkumar, Goel Astitva, Kanu Sumit (Northeastern University) | arXiv preprint | URL: [arXiv:2604.27234](https://ar5iv.labs.arxiv.org/html/2604.27234)（通过 ar5iv HTML 全文读取）
  - **核验状态**：✅ **全文可访问**（ar5iv HTML，含完整表格与算法伪码）。
  - **网络结构**（论文自述，可核验）：
    - **1D CNN**：3 层 Conv1D（kernel=3, same padding），通道 14→32→64→64；前两层后 Dropout(p=0.3)；Flatten → Linear(64×30→128) → ReLU → Dropout(0.3) → Linear(128→1)；**损失 = MSE**；优化器 RMSprop，lr=1e-3，weight decay=1e-5，batch=64，ReduceLROnPlateau(factor=0.5, patience=5)，early stop patience=20。
    - **LSTM**：**单层 LSTM，隐藏维 32**；取最后时间步 $h_T$；Dropout(0.5)；MLP 头 Linear(32→8)→ReLU→Linear(8→8)→ReLU→Linear(8→1)；**损失 = MSE**。
    - **预处理**：分段线性 RUL 标签，**上限截断 MAX_RUL = 130**；z-score 标准化（仅在训练集上拟合 scaler）；**滑动窗口 = 30 周期**，stride=1；按发动机 ID 做 80/20 划分。
    - **去冗余传感器**：FD001 去掉 s1,s5,s6,s10,s16,s18,s19 → 14 个；FD003 去掉 s1,s5,s10,s16,s18,s19 → 15 个。
  - **数据集**：C-MAPSS FD001（100 训练/100 测试，1 工况 1 故障）、FD003（100/100，1 工况 2 故障）。
  - **结果**（论文 Table III，实测）：
    | 模型 | FD001 RMSE | FD001 MAE | FD001 R² | FD001 NASA Score | FD003 RMSE | FD003 MAE | FD003 R² | FD003 NASA Score |
    |---|---|---|---|---|---|---|---|---|
    | Raw Ridge | 16.634 | 13.570 | 0.833 | 469.7 | 17.981 | 15.160 | 0.799 | 622.5 |
    | **1D CNN** | 16.971 | 12.868 | 0.826 | 365.0 | 15.678 | 11.299 | 0.847 | 647.6 |
    | **LSTM** | **14.931** | **11.732** | **0.865** | 410.97 | **14.204** | **10.612** | **0.874** | 409.1 |
    | Zheng et al. (转引) | 16.14 | — | — | 338 | 16.18 | — | — | 852 |
  - **消融结论**：4 层更深 CNN（kernel 3,5,7,3 + BatchNorm）在 FD001/FD003 上**反而更差** —— 100 台发动机样本量小，**正则化比加深网络更有效**。
  - **序列长度敏感性**（论文 Table IV，LSTM）：FD001 去掉最后 0/5/10/15 步 → RMSE 14.931/15.978/18.822/20.059；FD003 → 14.204/21.060/26.779/27.372。
  - **可核验性**：✅ 全文可访问。

### 1.2 Zheng et al. 2017 — LSTM（深度 LSTM 基线）

- **Long Short-Term Memory Network for Remaining Useful Life estimation** — Shuai Zheng, Kosta Ristovski, Ahmed Farahat, Chetan Gupta | *2017 IEEE International Conference on Prognostics and Health Management (ICPHM)*, Dallas, TX, pp. 88–95, 2017-06 | DOI: [10.1109/ICPHM.2017.7998311](https://doi.org/10.1109/ICPHM.2017.7998311)
  - **核验状态**：✅ Crossref 元数据全文核验（含被引 743 次、会议地点/日期）。
  - **网络结构**：论文提出**多层（deep）LSTM** 直接对原始传感器序列建模；论文自述其优于 CNN 与浅层方法，尤其在 NASA 评分下（该评分对**高估 RUL 惩罚更重**）。**具体层数/隐藏单元/dropout 数值：未核实**（IEEE 付费墙）。
  - **数据集**：C-MAPSS（FD001–FD004）。
  - **结果**：**FD001 RMSE = 16.14, Score = 338；FD003 RMSE = 16.18, Score = 852**（✅ 但注意：此数值我是在上述 arXiv:2604.27234 论文的 Table III 中读到的**转引数据**，非 Zheng 原文表格；Zheng 原文表格本次未能访问）。
  - **可核验性**：🟡 原文仅见摘要；数值转引自 [arXiv:2604.27234](https://ar5iv.labs.arxiv.org/html/2604.27234)。
  - 官方 PyTorch 复现参考：[survml/survml-lstm-rul-prediction](https://github.com/survml/survml-lstm-rul-prediction)（Zheng 2017 风格的 LSTM 在 C-MAPSS 上的实现）。

### 1.3 BiLSTM — 作者已核验的 BiLSTM RUL 论文

- **Remaining Useful Life Estimation in Prognostics Using Deep Bidirectional LSTM Neural Network** — Jiujian Wang, Guilin Wen, Shaopu Yang, Yongqiang Liu | *2018 Prognostics and System Health Management Conference (PHM-Chongqing)*, 2018-10 | DOI: [10.1109/PHM-Chongqing.2018.00184](https://doi.org/10.1109/PHM-Chongqing.2018.00184)
  - **核验状态**：✅ Crossref 元数据核验（标题/全部作者/会议/年月）。
  - **网络结构 / 数据集 / 结果**：**未核实**（IEEE 付费墙，仅见题录）。可作为"BiLSTM for RUL"的权威出处引用。
  - **可核验性**：🟡 仅见题录/摘要。
- **Deep convolutional neural network based regression approach for estimation of remaining useful life** — Giduthuri Sateesh Babu, Peilin Zhao, Xiao-Li Li | *Database Systems for Advanced Applications (DASFAA 2016)*, LNCS, pp. 214–228, 2016 | DOI: [10.1007/978-3-319-32025-0_14](https://doi.org/10.1007/978-3-319-32025-0_14)
  - **核验状态**：✅ Crossref 元数据全文核验（含 26 条参考文献列表）。
  - **贡献**：早期把深度 CNN 用于 RUL 回归的代表作（被 Li 2018、Zheng 2017、Narwariya 2020 等共同引用）。**具体结构/结果未核实**。
  - **可核验性**：🟡 仅见题录。

### 1.4 CNN-LSTM 混合 / 注意力

本次核验**未能找到一篇我已读通全文、可给出层栈+RMSE 的 CNN-LSTM+attention 原始论文**。可核验的**间接证据**（引用网络）如下，若需正式引用请自行获取原文：

- Akcay et al., *Attention and long short-term memory network for remaining useful lifetime predictions of turbofan engine degradation*, **Int. J. Prognostics and Health Management**, Vol. 10, 2019（题录见 [Crossref 10.3390/data6010005 的参考文献 14](https://api.crossref.org/works/10.3390/data6010005)）— 🟡 仅见题录。
- **LAMA-Net** 论文把 DAST 作为其编码器，并同时引用了多项 CNN-LSTM 融合工作（见 §3.2 全文），可作为综述性引证入口。
- **重点推荐的 Transformer 类（有明确结构，见 §1.6）**：DAST 的"传感器轴 + 时间步轴"双自注意力正是 CNN-LSTM+attention 思路的现代替代。

> ⚠️ 不建议在本笔记中编造 CNN-LSTM 混合模型的具体 RMSE；如需该数值，请提供可访问的 PDF。

### 1.5 TCN（时序卷积网络）

- **Remaining Useful Life Prediction for Turbofan Engine using SAE-TCN Model** — C. Luo, et al. | *2021 40th Chinese Control Conference (CCC)*, 2021（IEEE Xplore 文档号 9549698）| URL: [IEEE Xplore 9549698](https://ieeexplore.ieee.org/document/9549698/citations)；期刊扩展版：*Aerospace* 2023, 10(8):715, DOI: [10.3390/aerospace10080715](https://doi.org/10.3390/aerospace10080715)
  - **核验状态**：🟡 **仅见题录/引文页**（IEEE 与 MDPI 全文均被拒）。
  - **结构（据标题与题录）**：**SAE（稀疏自编码器）做特征提取 + TCN 做时序回归**。TCN 的核心为**因果空洞卷积（dilated causal convolution）+ 残差块**。具体层数/膨胀率/卷积核：**未核实**。
  - **结果**：**未核实**。
  - **可核验性**：🟡 仅见题录。
- 相关但**未核验**的 TCN 变体（搜索命中，仅供延伸检索，本笔记不背书其数字）：
  - *A multi-scale cross-dimension interaction approach with adaptive dilated TCN for RUL prediction*, Scientific Reports 2025 — [s41598-025-00572-8](https://www.nature.com/articles/s41598-025-00572-8)（我尝试抓取被 idp.nature.com 重定向拦截）
  - *Uncertainty-Aware Dual-Attention Temporal Convolutional Networks for RUL Prediction* — DOI: [10.21203/rs.3.rs-11127065/v1](https://doi.org/10.21203/rs.3.rs-11127065/v1)（Crossref 元数据核验到标题/作者，2026 预印本）

### 1.6 Transformer / 注意力 RUL

- **Dual-Aspect Self-Attention Based on Transformer for Remaining Useful Life Prediction (DAST)** — Zhizheng Zhang, Wen Song, Qiqiang Li | *IEEE Transactions on Instrumentation and Measurement*, 2022 | DOI: [10.1109/TIM.2022.3160561](https://doi.org/10.1109/TIM.2022.3160561)
  - **核验状态**：✅ Crossref 元数据核验；✅ **结构由第三方论文（LAMA-Net 全文）转述并核验**。
  - **网络结构（转述自 LAMA-Net 全文，可信度较高）**：Transformer 编码器由**传感器编码层（sensor encoder）+ 时间步编码层（time-step encoder）+ 特征融合层（feature fusion）**组成，**同时捕获时间步之间与不同传感器之间的依赖**；解码器与原始 Transformer 类似（Vaswani et al. 2017）。
  - **数据集**：C-MAPSS。
  - **结果**：**未核实**（DAST 原文未读到）。
  - **可核验性**：🟡 原文仅见题录；结构信息来自 [arXiv:2208.08388](https://arxiv.org/html/2208.08388v1) 全文转述。
- **用 Transformer/CNN 组合的 RUL 基准数值（可核验）**：见 §5.2 的 N-CMAPSS_DL 仓库实验结果表 —— **transformer（1.12M FLOPS）在 7 个 N-CMAPSS 子集上 RMSE = 4.68, NASA Score = 0.41**（11% 数据跳过，仅评估 critical RUL 半段）；**deepgrucnnfc（3.07M FLOPS）RMSE = 5.16, Score = 0.48**。同一仓库还给出 `transformer (smaller)` 在 DS02 上 critical-RUL RMSE = 3.6 / Score = 0.26，`Mobilenetv2` RMSE = 4.61 / Score = 0.35。✅ 全文可访问的官方 README。
- **Informer 类**：检索到中文期刊论文 *Device RUL prediction based on multi-scale work condition enhancement network and Informer*（[jsjclykz 摘要页](http://www.jsjclykz.com/jsjclykz/article/abstract/202402190184?st=aipub)）— 🟡 仅见摘要，**未核验其网络细节与指标**。建议把 "Informer"（Zhou et al., AAAI 2021, *Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting*）作为方法出处单独引用，而不是作为 RUL 论文引用。

### 1.7 图神经网络（多传感器结构）

- **Graph Neural Networks for Leveraging Industrial Equipment Structure: An application to Remaining Useful Life Estimation** — Jyoti Narwariya, Pankaj Malhotra, Vishnu TV, Lovekesh Vig, Gautam Shroff (TCS Research) | *AAAI Workshop DLGMA'20* | arXiv: [2006.16556](https://arxiv.org/abs/2006.16556) | DOI: [10.48550/arXiv.2006.16556](https://doi.org/10.48550/arXiv.2006.16556)
  - **核验状态**：✅ **全文可访问**（arXiv HTML）。
  - **网络结构（可核验）**：
    - 把设备建模为**有向图** $\mathcal{G}=(\mathcal{V},\mathcal{E})$，**节点 = 传感器子集（对应一个模块）**，**边 = 模块间依赖**；使用**入邻接矩阵 $\mathbf{A}^{in}$ 与出邻接矩阵 $\mathbf{A}^{out}$**。
    - 每个节点的多变量时序 $\mathbf{x}_j$ 先过**节点专属前馈网络 $M_j$** 映射到统一 $d$ 维，再送入**共享 GRU$_{TS}$** 得初始节点表示 $\mathbf{v}_j^0$。
    - **消息传递**：**GGNN（Gated Graph Neural Network）**，$\tau$ 步传播，更新式即 GRU 形式（式 4–7：更新门 $\mathbf{z}$、重置门 $\mathbf{r}$、$\tanh$ 候选、凸组合）；边函数 $f_{ij}$ 为带 **LeakyReLU** 的前馈层（原文 §3 图注为 leaky ReLU，式(1)注释为 ReLU）。
    - **聚合**：对最终节点表示 $\mathbf{v}_1^\tau,\dots,\mathbf{v}_{|\mathcal{V}|}^\tau$ 用**简单注意力机制**加权求和 → RUL 标量回归。端到端可微，SGD 训练。
    - 提出 **GNMR**（Gated Graph NN for Metric Regression），与 **GRU-MR**（把所有传感器拼接后过 GRU）对比。
  - **数据集**：NASA **C-MAPSS turbofan** 基准（21 个传感器按发动机模块分组为图节点）。
  - **结果**：论文声称 GNMR **优于若干 RNN/CNN 强基线**，且注意力能定位"即将失效的模块"（可解释性）。**具体 RMSE 数值未核实**（我抓取的 HTML 在实验表格前被截断）。
  - **可核验性**：✅ 正文（方法部分）可访问；结果表格未取到。

---

## 2. 不确定性量化（Uncertainty Quantification）

### 2.1 方法基石（三篇必引）

- **Dropout as a Bayesian Approximation: Representing Model Uncertainty in Deep Learning** — Yarin Gal, Zoubin Ghahramani | ICML 2016 | arXiv: [1506.02142](https://arxiv.org/abs/1506.02142)
  - **核验状态**：✅ 元数据核验（arXiv 页面命中的是 arXiv:1506.02142；本次通过 ar5iv 检索命中标题）。**方法要点**：测试时保持 dropout 开启（MC-Dropout），多轮随机前向得到预测分布，逼近变分贝叶斯后验。**可核验性**：🟡 仅见题录（未读全文）。
- **Simple and Scalable Predictive Uncertainty Estimation using Deep Ensembles** — Balaji Lakshminarayanan, Alexander Pritzel, Charles Blundell | NeurIPS 2017 | arXiv: [1612.01474](https://arxiv.org/abs/1612.01474)
  - **核验状态**：✅ 被多篇已读全文引用并转述（LAMA-Net、ar5iv:1903.09795 的 `NIPS2017_7219`）。
  - **方法要点（转述可核验）**：训练 $m$ 个**仅随机初始化 + 数据 shuffle 不同**的网络，集成预测均值 $\hat r=\frac1m\sum_i \hat r_i$，**经验标准差 ESD** $\hat u_{ESD}=\sqrt{\frac1m\sum_i(\hat r_i-\hat r)^2}$ 作为不确定性；配合**对抗训练（adversarial training）**与 **proper scoring rule**（回归用 Gaussian NLL）。**可核验性**：🟡 仅见题录 + 第三方转述。
- **Multi-Task Learning Using Uncertainty to Weigh Losses for Scene Geometry and Semantics** — Alex Kendall, Yarin Gal, Roberto Cipolla | CVPR 2018 | arXiv: [1705.07115](https://arxiv.org/abs/1705.07115)
  - **核验状态**：🟡 题录级（本次未抓取全文）。用途：多任务（HI + RUL）损失加权，把 $\frac{1}{2\sigma_k^2}\mathcal{L}_k + \log\sigma_k$ 作为可学习权重。

### 2.2 RUL 场景下的不确定性（可核验细节）

- **Data-driven Prognostics with Predictive Uncertainty Estimation using Ensemble of Deep Ordinal Regression Models (LSTM-OR)** — Vishnu TV, Diksha, Pankaj Malhotra, Lovekesh Vig, Gautam Shroff (TCS Research) | arXiv: [1903.09795](https://arxiv.org/abs/1903.09795)
  - **核验状态**：✅ **全文可访问**（ar5iv HTML，含全部公式）。
  - **网络结构 / 方法（可核验，公式级）**：
    - 把 RUL 回归改写为**序数回归（Ordinal Regression）**：把 $[0,r_u]$ 等分为 $K$ 个区间（长度 $c$），第 $k=\lceil r/c\rceil$ 个区间；构造**多标签目标** $\mathbf{y}=[y_1,\dots,y_K]$，$y_j=0\ (j<k)$，$y_j=1\ (j\ge k)$。
    - 主干：**多层 LSTM**（$L$ 层、每层 $h$ 单元，dropout 只加在**非循环连接**上），末层隐状态 $\mathbf{z}_T^L$ 过 sigmoid 输出层。
    - **损失**：$\mathcal{L}_{OR}=-\frac1K\sum_{j=1}^K\big[y_j\log\hat y_j+(1-y_j)\log(1-\hat y_j)\big]$（逐标签二元交叉熵平均）。
    - **删失数据（censored）可用**：对未失效设备，$y_j=0\ (j<k')$，$j\ge k'$ 的标签置为 unknown 并在损失中屏蔽，$K'=k'-1$。这是相对"指标回归"的关键优势（失效样本稀缺场景）。
    - **RUL 点估计**：$\hat r = r_u\big(1-\frac1K\sum_{j=1}^K\hat y_j\big)$（类似 Chang et al. 2011 的期望解码）。
    - **不确定性**：训练 $m$ 个 LSTM-OR（不同随机初始化 + shuffle）构成**集成**；$\hat r=\frac1m\sum_i\hat r_i$；$\hat u_{ESD}=\sqrt{\frac1m\sum_i(\hat r_i-\hat r)^2}$，并在 hold-out 验证集上 min–max 归一化。论文称 ESD 比熵更稳健。
    - **不确定性有效性判据（论文给出，可作为验收标准）**：① 低不确定性应对应低误差、高不确定性对应高误差；② 临近失效时不确定性应下降。
  - **数据集**：NASA C-MAPSS turbofan。
  - **结果**：论文声称 LSTM-OR 显著优于指标回归基线，尤其"失效训练样本稀缺"时；集成同时改善 RUL 精度与不确定性质量。**具体 RMSE/PICP 数值未核实**（HTML 在实验表格前截断）。
  - **可核验性**：✅ 方法/公式全文可访问。
- **Turbofan Engine Remaining Useful Life Prediction with Reliable Prediction Intervals via LSTM-Based Quantile Regression** — *Sensors* (MDPI), 26(7):2249 | URL: [mdpi.com/1424-8220/26/7/2249](https://www.mdpi.com/1424-8220/26/7/2249)
  - **核验状态**：⛔ 正文 **403 Access Denied**；但 **公式在我抓取到的搜索引擎片段中可见**（片段明确包含 `MPIW = (1/N)Σ(Û_i − L̂_i)`）。
  - **方法（据标题/片段）**：**LSTM + 分位数回归（quantile regression / pinball loss）**，直接输出 RUL 预测区间；用 **PICP / MPIW** 评估。
  - **结果**：**未核实**。**可核验性**：⛔ 仅见标题 + 片段中的公式。
- **Conformal Prediction Intervals for Remaining Useful Lifetime Estimation** — Alireza Javanmardi, Eyke Hüllermeier | arXiv: [2212.14612](https://arxiv.org/abs/2212.14612) | DOI: [10.48550/arXiv.2212.14612](https://doi.org/10.48550/arXiv.2212.14612)
  - **核验状态**：✅ **摘要全文核验**（arXiv abs 页）。
  - **方法（可核验，摘要级）**：用**保形预测（conformal prediction, CP）**把任意**单点 RUL 预测器**转成**区间预测器**；在极弱假设下**形式化保证**真实 RUL 以预先指定的置信度落在预测区间内。研究了 **3 种 CP 算法**。
  - **被保形的两个基学习器（可核验）**：**deep CNN** 与 **gradient boosting**。
  - **数据集**：**C-MAPSS**。
  - **结果**：**未核实**（未读全文表格）。**可核验性**：🟡 摘要可访问，正文 PDF 未解析。
- **Reliability / 概率校准路线（题录级，供延伸）**：
  - *Remaining Useful Life Prediction and Uncertainty Quantification with Multi-Branch Deep Networks and Probabilistic Calibration* — IEEE, 文档 11347806 — 🟡 仅见题录。
  - *Counterfactual explanations for remaining useful life estimation within a Bayesian framework* — Information Fusion, S1566253525000454（页面片段含 "B-LSTM vs LSTM" 比较）— 🟡 仅见片段。
- **工程推荐（本笔记的综合建议，非文献结论）**：**Deep Ensembles（m=5）+ 分位数/高斯 NLL 头**是性价比最高的组合：集成给出 epistemic 不确定性，NLL/分位数头给出 aleatoric 不确定性，且都能用 PICP/MPIW/NLL 定量验收。Conformal prediction 作为**事后校准层**加在最外层，可给出分布无关的覆盖率保证。

---

## 3. 迁移学习 / 域适应

### 3.1 方法基石

- **Domain-Adversarial Training of Neural Networks (DANN)** — Yaroslav Ganin, Evgeniya Ustinova, Hana Ajakan, Pascal Germain, Hugo Larochelle, François Laviolette, Mario Marchand, Victor Lempitsky | *JMLR* 17(59):1−35, 2016 | arXiv: [1505.07818](https://arxiv.org/abs/1505.07818)
  - **核验状态**：✅ 被 LAMA-Net 全文以 `Ganin et al. (2016)` 引用并转述；✅ 检索命中其被 PHM 域适应工作广泛使用。
  - **方法要点**：**梯度反转层（Gradient Reversal Layer, GRL）** + 域判别器，使特征提取器学到**域不变**表示（对抗训练）。**可核验性**：🟡 原文题录级；方法为公知。
  - RUL 上的应用（题录级）：*de Oliveira da Costa et al. (2020)* 将**无监督 DANN 用于 RUL 预测**（转述自 LAMA-Net 全文 §2.2）。

### 3.2 C-MAPSS 跨工况/跨子集域适应（可核验全文）

- **LAMA-Net: Unsupervised Domain Adaptation via Latent Alignment and Manifold Learning for RUL Prediction** — Manu Joseph, Varchita Lalwani (Thoucentric) | arXiv: [2208.08388](https://arxiv.org/html/2208.08388v1) (2022-08-17)
  - **核验状态**：✅ **全文可访问**（arXiv HTML，含全部公式与结构描述）。
  - **网络结构（可核验，公式级）**：
    - **Siamese 双流编码器–解码器**，源域与目标域**共享全部权重**。
    - **编码器 = Transformer，具体采用 DAST**（传感器编码层 + 时间步编码层 + 特征融合层；解码器同原版 Transformer）。
    - **Squeeze Layer / Expand Layer**：显式引入瓶颈 $\mathcal{C}\in\mathbb{R}^B$（$B\ll M$），使域对齐发生在低噪空间。
    - **潜在对齐损失**：**MMD（Maximum Mean Discrepancy）**，$\mathrm{MMD}^2(\mathcal{C}_s,\mathcal{C}_t)=\big\|\frac1{N_s}\sum_i\phi(x_s^i)-\frac1{N_t}\sum_i\phi(x_t^i)\big\|^2_{\mathcal{H}_\phi}$（RBF 核，RKHS 范数）。同时对瓶颈 $\mathcal{C}$ 与解码输出 $\mathcal{O}$ 两处做对齐。
    - **RUL 损失**：$\mathcal{L}_{RUL}=\frac1{N_s}\sum_i(y_s^i-\hat y_s^i)^2$（MSE）；另有**重构损失**与**流形学习/光滑性约束（uniform continuity）**。
    - **无监督**：目标域**无标签**（unsupervised homogeneous DA），$N_s=N_t$。
  - **数据集**：NASA **C-MAPSS**（四个子集，不同工况与故障模式），做跨域迁移。
  - **结果**：论文称优于其他 DA 基线。**具体跨域 RMSE 未核实**（HTML 在实验表格前截断）。**可核验性**：✅ 方法全文可访问。
  - 对比方法（同文转述，可作为综述清单）：AdaBN + DCNN (Li, Li & He 2019)、**DSARN** 深度子域自适应回归网络 (Ding, Jia & Cao 2021)、对抗+对比两步域适应 (Ragab et al. 2021)、**BiLSTM 迁移** (Zhang et al. 2018，需少量目标域标签)。⚠️ 同文指出：**从多工况迁移到单工况时，迁移学习反而可能变差**（重要负面结论，值得写进综述）。

### 3.3 其他可核验线索

- **Remaining useful lifetime prediction via deep domain adaptation** — Serkan Akcay, et al. | *Reliability Engineering & System Safety*, Vol. 195, 106682, 2020 | DOI: [10.1016/j.ress.2019.106682](https://doi.org/10.1016/j.ress.2019.106682) — ✅ Crossref 元数据核验（引自 [Crossref 10.3390/data6010005 参考文献 7](https://api.crossref.org/works/10.3390/data6010005)）。🟡 原文未读。
- **Remaining useful life predictions for turbofan engine degradation using semi-supervised deep architecture** — Ushakov et al. | *RESS* 183:240–, 2019 | DOI: [10.1016/j.ress.2018.11.027](https://doi.org/10.1016/j.ress.2018.11.027) — ✅ Crossref 元数据核验。🟡 原文未读。
- **A novel deep joint distribution alignment network for unsupervised remaining useful life prediction via variational auto-encoder** — *RESS*, 2026 | DOI: [10.1016/j.ress.2026.002](https://www.sciencedirect.com/science/article/abs/pii/S0951832026006721)（ScienceDirect PII S0951832026006721）— ⛔ 仅见题录。
- **STARNet: Stacked Transfer-Aware for Robust RUL Prediction for C-MAPSS Multi-Regime Engines** — IEEE Access (文档 11394718) — 🟡 仅见题录（PDF 片段可见）。

---

## 4. 多任务 / 健康阶段 / 自监督

### 4.1 健康阶段划分（Health Stage Division）与变点检测

- **A dual-LSTM framework combining change point detection and remaining useful life prediction** — J. Shi, et al. | *Reliability Engineering & System Safety*, Vol. 205, 107257, 2021 | DOI: [10.1016/j.ress.2020.107257](https://doi.org/10.1016/j.ress.2020.107257)
  - **核验状态**：✅ Crossref 元数据核验（引自 [Crossref 10.3390/data6010005 参考文献 17](https://api.crossref.org/works/10.3390/data6010005)）。
  - **方法（据标题）**：**先做变点检测（change point detection）划分健康阶段，再用 dual-LSTM 分别预测**。这是"健康阶段划分 + 分段 RUL"的权威出处之一。**细化算法与指标未核实**。**可核验性**：🟡 仅见题录。
- **Hierarchical RUL Prediction for Turbofan Engines Based on Health Stage Classification and Change Point-Guided Data Augmentation** — IEEE, 文档 11097279 | URL: [IEEE Xplore 11097279](https://ieeexplore.ieee.org/abstract/document/11097279/authors)
  - **核验状态**：🟡 **仅见摘要/引文页**，但片段可核验两点：① 该文使用**评分函数（scoring function）与 RMSE 两个指标**；② 主题为**健康阶段分类 + 变点引导的数据增强**。**具体划分准则（3σ / FCM）与结果未核实。**
- **关于 3-sigma 与 FCM（Fuzzy C-Means）**：本次核验**未找到一篇我读通全文并能给出 3σ 或 FCM 明确算法步骤的原始论文**。建议引用路线：把 **§6.1 的 Saxena 2010 指标框架** + 上述变点检测论文作为方法锚点；FCM 路线可检索 *"An Integrated Methodology of Subtractive C-Means Clustering and Similarity Algorithms for Remaining Useful Life Prediction and Health State Estimation"*（[scilit 记录](https://www.scilit.com/publications/a9380b269f517a8df54b3484c11133f3)）— ⛔ 仅见题录。**⚠️ 不要把 3σ/FCM 的具体参数写成文献结论。**

### 4.2 联合 HI + RUL 学习（多任务）

- **An ensemble framework based on convolutional bi-directional LSTM with multiple time windows for remaining useful life estimation** — Tangbin Xia, et al. | *Computers in Industry*, Vol. 115, 103182, 2020 | DOI: [10.1016/j.compind.2019.103182](https://doi.org/10.1016/j.compind.2019.103182) — ✅ Crossref 元数据核验（引自 [Crossref 10.3390/data6010005 参考文献 19](https://api.crossref.org/works/10.3390/data6010005)）。🟡 原文未读。
- **A recurrent neural network based health indicator for remaining useful life prediction of bearings** — Liang Guo, et al. | *Neurocomputing*, Vol. 240, pp. 98–109, 2017 | DOI: [10.1016/j.neucom.2017.02.045](https://doi.org/10.1016/j.neucom.2017.02.045) — ✅ Crossref 元数据核验（同时出现在 [RESS 10.1016/j.ress.2017.11.021 参考文献 46](https://api.crossref.org/works/10.1016/j.ress.2017.11.021) 与 [IEEE TR 10.1109/TR.2018.2882682](https://api.crossref.org/works/10.1109/TR.2018.2882682)）。**这是"RNN 构建健康指标 HI → 再估 RUL"的代表作**。🟡 原文未读。
- **Multi-sensor prognostics using an unsupervised health index based on LSTM encoder-decoder** — Pankaj Malhotra, Vishnu TV, Anusha Ramakrishnan, Gaurangi Anand, Lovekesh Vig, Puneet Agarwal, Gautam Shroff | arXiv: [1608.06154](https://arxiv.org/abs/1608.06154)
  - **核验状态**：✅ 被三篇已核验论文共同引用（[RESS 10.1016/j.ress.2017.11.021 参考文献 47](https://api.crossref.org/works/10.1016/j.ress.2017.11.021)、[ICPHM 10.1109/ICPHM.2017.7998311](https://api.crossref.org/works/10.1109/ICPHM.2017.7998311)、[arXiv:1903.09795](https://arxiv.org/abs/1903.09795)）。
  - **方法（据标题）**：**LSTM 编码器–解码器**做**无监督健康指标（health index）**构建，面向多传感器数据。🟡 原文未读。
- **多任务损失加权**：用 Kendall et al. 2018（§2.1）的**不确定性加权**，把 HI 回归损失与 RUL 回归损失按可学习 $\sigma_k$ 加权。

### 4.3 自监督 / 对比学习预训练

- **Bearings RUL prediction based on contrastive self-supervised learning** — *IFAC-PapersOnLine*, Vol. 56, No. 2, 2023（ScienceDirect PII S2405896323009722）| DOI: [10.1016/j.ifacol.2023.10.604](https://doi.org/10.1016/j.ifacol.2023.10.604) | HAL 全文镜像: [hal-04632423](https://hal.science/hal-04632423v1/document)
  - **核验状态**：✅ DOI 经 Crossref 解析确认指向 ScienceDirect PII S2405896323009722（我抓取 [10.1016/j.ifacol.2023.10.1610](https://api.crossref.org/works/10.1016/j.ifacol.2023.10.1610) 时未能直接命中，但 ScienceDirect 页面 URL 与 SLUB 目录记录一致）。
  - **方法（据标题）**：**对比自监督学习（contrastive SSL）预训练 → 轴承 RUL 预测**。
  - **结果**：**未核实**。**可核验性**：🟡 仅见题录 + HAL 全文链接（未解析 PDF）。
- **Multisensor Contrast Neural Network for Remaining Useful Life Prediction of Rolling Bearings under Scarce Labeled Data** — IEEE, 文档 11293078 | 片段提到 **SSPCL（Self-Supervised Pretraining via Contrastive Learning, Ding et al.）** — 🟡 仅见片段。
- **Lei et al. 2018 系统综述（含 HI 构建与健康阶段）**：**Machinery health prognostics: A systematic review from data acquisition to RUL prediction** — Yaguo Lei, Naipeng Li, Liang Guo, Ningbo Li, Tao Yan, Jing Lin | *Mechanical Systems and Signal Processing*, Vol. 104, pp. 799–834, 2018 | DOI: [10.1016/j.ymssp.2017.11.016](https://doi.org/10.1016/j.ymssp.2017.11.016)
  - **核验状态**：✅ Crossref 元数据核验（引自 [Crossref 10.3390/data6010005 参考文献 3](https://api.crossref.org/works/10.3390/data6010005)）；✅ 西安交大机构库页面可见 — [scholar.xjtu.edu.cn](https://scholar.xjtu.edu.cn/en/publications/machinery-health-prognostics-a-systematic-review-from-data-acquis/)。
  - **中文经典综述对应**：本文即该方向最权威的系统综述之一，覆盖数据采集→HI 构建→RUL 预测全链路。🟡 正文未读。

---

## 5. 数据集（含下载地址）

### 5.1 数据集总表

| 数据集 | 官方下载 URL | 通道数 / 传感器 | 单元数与样本数 | 采样率 | 适用任务 | 核验状态 |
|---|---|---|---|---|---|---|
| **NASA C-MAPSS** (FD001–FD004) | [data.nasa.gov CMAPSSData.zip](https://data.nasa.gov/docs/legacy/CMAPSSData.zip) ；镜像 [Zenodo 15346912](https://zenodo.org/records/15346912)（DOI [10.5281/zenodo.15346912](https://doi.org/10.5281/zenodo.15346912)） | 26 列：unit, time, **3 个操作设定** + **21 个传感器**（表格文本写 "26 columns" 含 unit/time） | FD001 100/100；FD002 260/**259**；FD003 100/100；FD004 248/**249** | 每行 = 1 个运行周期（cycle） | 涡扇发动机 RUL 回归 | ✅ **下载 URL 与全部单元数已核验**（data.gov 官方页面） |
| **N-CMAPSS** (Turbofan Engine Degradation Simulation Data Set-2) | NASA PCoE 仓库 [ti.arc.nasa.gov PCoE prognostic-data-repository](https://ti.arc.nasa.gov/tech/dash/groups/pcoe/prognostic-data-repository/) ；备用 [Google Drive 镜像](https://drive.google.com/drive/folders/1HtnDBGhMoAe53hl3t1XeCO9Z8IKd3-Q-)；PHM Data Challenge 2021 说明 [data.phmsociety.org PDF](https://data.phmsociety.org/wp-content/uploads/sites/9/2021/08/2021_Data_Challenge.pdf) | 原始 **~47 列**，其中**物理传感器 20 个**（仓库实测输入为 `(samples, 50, 20)`） | 文件：DS01-005, DS02-006, DS03-012, DS04, DS05, DS06, DS07, DS08a-009, DS08c-008（**9 个**；DS008d 官方称已损坏）；DS02: 训练 6 台 / 测试 3 台；DS03: 训练 9 / 测试 6；DS01/04/05/06/07/08c: 训练 6 / 测试 4；DS08a: 训练 9 / 测试 6 | **1 Hz**（仓库默认下采样 10× → 0.1 Hz） | RUL 回归 + **故障诊断**（含 health/fault class 标签），真实飞行工况 | ✅ **结构、文件清单、训练/测试划分、1 Hz 均从我实际抓取到的官方 README 核验**；⚠️ PCoE 主站 URL 未逐字节验证可下载性 |
| **FEMTO-ST / PRONOSTIA 轴承** | NASA PCoE 仓库的 "Bearing Data Set" / IEEE PHM 2012 Challenge 页面；镜像 [OpenXLab PRONOSTIA_Bearing_Dataset](https://openxlab.org.cn/datasets/OpenDataLab/PRONOSTIA_Bearing_Dataset) | 加速度计 **水平 + 垂直** 两路（另有温度） | **17 个轴承**（6 个训练工况 + 11 个测试） | **25.6 kHz**，每 10 s 采 0.1 s | 轴承 RUL，加速退化 | 🟡 **仅见题录/镜像页**；原始 Nectoux et al. 2012 文献未读 |
| **XJTU-SY 轴承** | 官方仓库 [WangBiaoXJTU/xjtu-sy-bearing-datasets](https://github.com/WangBiaoXJTU/xjtu-sy-bearing-datasets)（[README 全文](https://raw.githubusercontent.com/WangBiaoXJTU/xjtu-sy-bearing-datasets/master/README.md)）；作者主页 [biaowang.tech](http://biaowang.tech)；Google Drive / Dropbox / MediaFire / MEGA / 百度网盘链接见 README | 水平 + 垂直加速度（2 通道） | **15 个滚动轴承**，加速退化实验至完全失效 | 参考文献常用 25.6 kHz / 1.28 s / 每 1 min（⚠️ 我未在 README 中逐项核验，属常见用法） | 轴承 RUL | ✅ **仓库与下载链接核验**；⚠️ 采样率细节未核实 |
| **NASA PCoE 仓库（总入口）** | [ti.arc.nasa.gov/tech/dash/groups/pcoe/prognostic-data-repository](https://ti.arc.nasa.gov/tech/dash/groups/pcoe/prognostic-data-repository/) | — | 收录 Turbofan / Milling / Battery / Bearing 等 | — | 统一的 PHM 数据索引 | 🟡 URL 在多个已核验来源中被引用（含 Crossref 摘要文本），**未逐字节打开** |
| **IMS (Rexnord) 轴承** | 镜像仓库 [Sruthi96200/NASA-Bearing-Dataset](https://github.com/Sruthi96200/NASA-Bearing-Dataset) | 振动（每文件 8 通道：4 轴承 × 2 轴） | **3 组测试**（1st/2nd/3rd test），4 个轴承 | **20 kHz** | 轴承故障退化 | 🟡 镜像仓库描述核验（片段）；官方 NASA 页面未打开 |
| **NASA Milling (PHM 2010 Data Challenge)** | [IEEE DataPort: 2010 PHM Society Conference Data Challenge](https://ieee-dataport.org/documents/2010-phm-society-conference-data-challenge) | 6 通道：**声发射 AE、振动（主轴/工作台）、电流、电压** 等 | 多次铣削走刀（cut） | — | **刀具磨损**预测（非 RUL 严格意义） | 🟡 仅见 DataPort 题录 |

### 5.2 C-MAPSS FD001–FD004 官方描述（逐字核验）

来源：[data.gov — CMAPSS Jet Engine Simulated Data](https://catalog.data.gov/dataset/cmapss-jet-engine-simulated-data)（Published by PCoE / NASA；Catalog Last Checked 2026-06-16）

> - 每个数据集分为训练/测试子集；每条时间序列来自**不同发动机**（同一机队的发动机）。
> - **3 个操作设定（operational settings）**对性能有实质影响，已包含在数据中；数据含**传感器噪声**。
> - 训练集：故障从某点开始增长直至系统失效。测试集：序列在系统失效前的某点结束。
> - 目标是预测测试集中距离失效的剩余运行周期数；**同时提供真实 RUL 向量**。
> - 数据格式：**空格分隔的 26 列数字文本**；每行是单个运行周期的快照。列定义：1) unit number 2) time in cycles 3) op setting 1 4) op setting 2 5) op setting 3 6) sensor 1 … 26) sensor 26。

| 子集 | 训练轨迹 | 测试轨迹 | 工况数 | 故障模式 |
|---|---|---|---|---|
| **FD001** | 100 | 100 | ONE (Sea Level) | ONE（HPC 退化） |
| **FD002** | 260 | **259** | SIX | ONE（HPC 退化） |
| **FD003** | 100 | 100 | ONE (Sea Level) | TWO（HPC + Fan 退化） |
| **FD004** | 248 | **249** | SIX | TWO（HPC + Fan 退化） |

> ⚠️ **常见错误**：FD002 测试集是 **259** 不是 260；FD004 测试集是 **249** 不是 248。请以官方页面为准。

### 5.3 N-CMAPSS 关键事实（逐字核验自官方仓库 README）

来源：[mohyunho/N-CMAPSS_DL README](https://raw.githubusercontent.com/mohyunho/N-CMAPSS_DL/main/README.md)、[ka3asagi/N-CMAPSS_DL README](https://raw.githubusercontent.com/ka3asagi/N-CMAPSS_DL/master/README.md)

- 数据集 = **Turbofan Engine Degradation Simulation Data Set-2（N-CMAPSS）**，从 NASA PCoE 仓库下载。
- 文件 `.h5` 格式；**DS01 用于基于模型的诊断，DS02 用于数据驱动预测**。
- **窗口长度 w=50，stride s=1，下采样 sampling=10**，输入维度 `(samples, 50, 20)` → **20 个物理传感器**。
- **采样率 1 Hz**；下采样 10 → 0.1 Hz。
- 训练/测试单元划分（逐子集核验）：DS02 = 训练 {2,5,10,16,18,20} / 测试 {11,14,15}；DS03 = 训练 {1..9} / 测试 {10..15}；DS01/04/05/06/07/08c = 训练 {1..6} / 测试 {7..10}；DS08a-009 = 训练 {1..9} / 测试 {10..15}。**DS008d 官方标注为损坏，可忽略。**
- **损失函数实验（MSE 最优）**，GRU+CNN+FC 模型：

| 损失函数 | RMSE | NASA Score |
|---|---|---|
| Huber | 7.93 | 1.13 |
| NASAScore | 7.82 | 1.05 |
| MSLE | 7.51 | 0.88 |
| **MSE** | **6.38** | **0.71** |

- **RUL 区间分段评估（同样本量）**：whole dataset RMSE 11.16 / Score 2.09；first half RMSE 13.69 / Score 2.67；**second half（critical RUL）RMSE 9.94 / Score 1.73** → **临近失效段显著更准**（重要结论）。
- **飞行阶段（flight class）**：Class1 (15973 样本) RMSE 8.39 / Score 0.87；Class2 (31572) RMSE 9.76 / Score 1.38；Class3 (42274) RMSE 10.58 / Score 2.31。
- **`-skip` 剔除起飞/降落噪声**（DS02）：skip 0% → RMSE 8.19；10% → 6.44；15% → 7.69；20% → **5.99**；30% → 8.47。**10% 为甜点（20% 数字更好但丢弃数据过多）**。
- **跨模型对比**（1.12M FLOPS 的 transformer 最省算力且最优，见 §1.6）。

> ⚠️ N-CMAPSS 原始论文的官方出处（DOI 经 Crossref 完整核验）：
> **Aircraft Engine Run-to-Failure Dataset under Real Flight Conditions for Prognostics and Diagnostics** — Manuel Arias Chao, Chetan Kulkarni, Kai Goebel, Olga Fink | *Data* (MDPI), Vol. 6, No. 1, Article 5, 2021-01-13 | DOI: [10.3390/data6010005](https://doi.org/10.3390/data6010005)。被引 302 次。摘要核验要点：基于 **C-MAPSS 仿真模型**生成；相比前人工作增加**两层保真度**：① 采用**商用客机实录的真实飞行工况**；② 把**退化过程与运行历史关联**；同时提供 **health / fault class**，因此**既可用于预测也可用于故障诊断**。

### 5.4 XJTU-SY 官方引用（逐字核验自仓库 README）

> Biao Wang, Yaguo Lei, Naipeng Li, Ningbo Li, **"A Hybrid Prognostics Approach for Estimating Remaining Useful Life of Rolling Element Bearings"**, *IEEE Transactions on Reliability*, vol. 69, no. 1, pp. 401–412, 2020. DOI: [10.1109/TR.2018.2882682](https://doi.org/10.1109/TR.2018.2882682)

✅ Crossref 完整核验：作者 Biao Wang / Yaguo Lei / Naipeng Li / Ningbo Li，vol. 69, no. 1, pp. 401–412, 2020-03，被引 1806 次。数据集提供方：西安交通大学设计科学与基础部件研究所 + 长兴昇阳科技（Changxing Sumyoung Technology）；数据为 **15 个滚动轴承的完整 run-to-failure 加速退化实验**。

---

## 6. 评价指标

### 6.1 权威出处（必引）

- **Metrics for Offline Evaluation of Prognostic Performance** — Abhinav Saxena, Jose Celaya, Bhaskar Saha, Sankalita Saha, Kai Goebel (NASA Ames / SGT / MCT) | *International Journal of Prognostics and Health Management (IJPHM)*, Vol. 1, No. 1, 2010 | DOI: [10.36001/ijphm.2010.v1i1.1336](https://doi.org/10.36001/ijphm.2010.v1i1.1336) | 文章页: [papers.phmsociety.org/.../1336](https://papers.phmsociety.org/index.php/ijphm/article/view/1336) | 官方 PDF 镜像: [c3.ndc.nasa.gov 2010_IJPHM_Metrics.pdf](https://c3.ndc.nasa.gov/dashlink/static/media/publication/2010_IJPHM_Metrics.pdf)
  - **核验状态**：✅ **文章页全文核验**（DOI、五位作者及全部单位、摘要、完整参考文献表）。⛔ PDF 未能解析（沙箱无法下载 PDF）。
  - **内容（摘要逐字核验）**：提出若干**面向预测（prognostics）的新型评价指标**并详述其解释与使用方法；这些指标**能够纳入预测算法的概率不确定性估计**；除定量评估外还提供**综合可视化视角**用于设计预测系统；给出针对不同应用的**定制化建议与选择指南**；最后提出**形式化符号框架（formal notational framework）**以标准化后续发展。
  - **关键词**：preventive maintenance, prognostic performance, prognostics, remaining useful life (RUL)。
  - **注意**：该文参考文献中列有 **Saxena, Celaya, Balaban, Goebel, Saha, Saha, et al. (2008), "Metrics for Evaluating Performance of Prognostics Techniques", PHM08** —— 这是同一指标体系的**会议版前身**，可一并引用。
- **Damage propagation modeling for aircraft engine run-to-failure simulation** — Abhinav Saxena, Kai Goebel, Don Simon, Neil Eklund | *2008 International Conference on Prognostics and Health Management (PHM08)*, Denver, CO, pp. 1–9, 2008-10 | DOI: [10.1109/PHM.2008.4711414](https://doi.org/10.1109/PHM.2008.4711414)
  - **核验状态**：✅ Crossref 完整元数据（四位作者、页码 1–9、会议日期 2008-10-06~09、被引 1454 次）。
  - **双重作用**：① **C-MAPSS FD001–FD004 数据的原始出处**；② **PHM08 非对称评分函数与数据挑战的出处**。官方 PDF: [c3.ndc.nasa.gov 2008_IEEEPHM_CMAPPSDamagePropagation.pdf](https://c3.ndc.nasa.gov/dashlink/static/media/publication/2008_IEEEPHM_CMAPPSDamagePropagation.pdf)（⛔ PDF 未能解析）。
- **Review and analysis of algorithmic approaches developed for prognostics on CMAPSS dataset** — E. Ramasso, A. Saxena | *Annual Conference of the PHM Society*, 2014, pp. 1–11 — ✅ 题录核验（引自 [Crossref 10.1007/978-3-319-32025-0_14 参考文献 17](https://api.crossref.org/works/10.1007/978-3-319-32025-0_14)）。**这是 C-MAPSS 上"各算法 Score/RMSE 横向对比"的权威综述**，做基准对比时强烈建议引用。
  - 另见 Ramasso, *Investigating computational geometry for failure prognostics*, IJPHM 5(1):005, 2014 — ✅ 题录核验（见 [RESS 10.1016/j.ress.2017.11.021 参考文献 42](https://api.crossref.org/works/10.1016/j.ress.2017.11.021)）。
- **Prognostic algorithm categorization with PHM challenge application** — J. B. Coble, J. W. Hines | *PHM08*, 2008 — ✅ 题录核验（见同一 Crossref 参考文献表 43）。PHM08 挑战赛的算法分类与评分应用。

### 6.2 指标公式

#### (1) RMSE（均方根误差）

$$\mathrm{RMSE}=\sqrt{\frac1N\sum_{i=1}^{N}\big(\hat y_i-y_i\big)^2}$$

> 核验来源：公式形式在多个已抓取的 IEEE/MDPI 论文片段中一致出现，例如 [IEEE Xplore 10478510 PDF 片段](https://xplorestaging.ieee.org/ielx7/6287639/10380310/10478510.pdf?arnumber=10478510) 明确给出 `RMSE = sqrt((1/N) Σ (Y_i − Ŷ_i)²)`。
> ⚠️ 注意量纲：C-MAPSS 的 RUL 以 **cycle** 为单位，RMSE 无单位但语义为"周期"。

#### (2) MAE（平均绝对误差）

$$\mathrm{MAE}=\frac1N\sum_{i=1}^{N}\big|\hat y_i-y_i\big|$$

#### (3) NASA PHM08 非对称评分函数（核心指标）

$$S=\sum_{i=1}^{N}s_i,\qquad s_i=\begin{cases}\exp\!\left(-\dfrac{d_i}{a_1}\right)-1, & d_i<0\\[6pt]\exp\!\left(\dfrac{d_i}{a_2}\right)-1, & d_i\ge 0\end{cases}\qquad d_i=\hat y_i-y_i$$

其中 $\hat y_i$ 为预测 RUL，$y_i$ 为真实 RUL，$d_i$ 为预测误差。

**常数与符号约定：**

| 来源 | $a_1$ | $a_2$ | 约定 |
|---|---|---|---|
| [arXiv:2604.27234](https://ar5iv.labs.arxiv.org/html/2604.27234)（✅ 我读到完整公式） | **13**（$d_i<0$ 分支） | **10**（$d_i\ge0$ 分支） | $h_i=\hat y_i-y_i$；低分更好 |
| [NASA 2008 PHM 论文 PDF 片段](https://c3.ndc.nasa.gov/dashlink/static/media/publication/2008_IEEEPHM_CMAPPSDamagePropagation.pdf) | 片段字面为 `a_1 = 10, a_2 = 13` | 同左 | 与上表**互为对调** |

**⚠️ 重要核验说明**：这两组写法**互为 $a_1/a_2$ 对调**，取决于作者把 $d$ 定义为"预测−真实"还是"真实−预测"，以及哪个分支代表**低估（over-estimation 的反面）**。
- 物理上**唯一确定**的语义是：**RUL 高估（预测比真实大，危险 → 维护来不及）必须被惩罚得更重**。
- 因此：**只要保证 $d$ 符号与 $a$ 的搭配使"高估时的指数增长更快"，两种写法就是同一函数。**
- **本笔记的建议（工程实践）**：统一采用 $\;d_i=\hat y_i-y_i\;$（预测−真实），并令 **$a_1=13$（$d<0$，即低估，惩罚较缓）、$a_2=10$（$d\ge0$，即高估，惩罚更陡）**，即与 [arXiv:2604.27234](https://ar5iv.labs.arxiv.org/html/2604.27234) 一致。
- **若要在论文中引用原式**：请以 **Saxena et al. 2008 / 2010 原文 PDF** 为准（我无法解析该 PDF，故不替你断言原文的字母编号），并**在文中显式写出你的 $d$ 定义**，避免审稿歧义。
- **Score 的性质（可核验）**：单点误差即可产生指数放大 → 少量临近失效的**乐观（高估）离群点**会**主导总分**（该观察在 [arXiv:2604.27234](https://ar5iv.labs.arxiv.org/html/2604.27234) 的 §IV-C 中明确写出）。因此 Score 与 RMSE 常需**成对报告**。
- **PHM08 官方出处**：Saxena & Goebel, *PHM08 Challenge Data Set*, NASA Ames Prognostics Data Repository ✅ 题录核验（见 [Crossref 10.3390/data6010005 参考文献 10](https://api.crossref.org/works/10.3390/data6010005)）。

#### (4) PICP（Prediction Interval Coverage Probability）

$$\mathrm{PICP}=\frac1N\sum_{i=1}^{N}\mathbb{1}\big[L_i\le y_i\le U_i\big]$$

$\mathbb{1}[\cdot]$ 为指示函数；$L_i,U_i$ 为第 $i$ 个样本的预测区间下/上界。**理想值应接近名义置信水平**（如 90% 区间 → PICP ≈ 0.90）。

#### (5) MPIW / NMPIW（平均预测区间宽度，越窄越好）

$$\mathrm{MPIW}=\frac1N\sum_{i=1}^{N}\big(\hat U_i-\hat L_i\big)$$

> ✅ **公式已核验**：在 [Sensors 26(7):2249 PDF 片段](https://www.mdpi.com/1424-8220/26/7/2249/pdf) 中逐字出现为 `MPIW = (1/N) Σ (Û_i − L̂_i)`。

$$\mathrm{NMPIW}=\frac{\mathrm{MPIW}}{y_{\max}-y_{\min}}\quad(\text{归一化到 }[0,1])$$

#### (6) PINAW

$$\mathrm{PINAW}=\frac1{N\,R}\sum_{i=1}^{N}\big(U_i-L_i\big),\qquad R=y_{\max}-y_{\min}$$

#### (7) $\alpha$-$\lambda$ 精度（$\alpha$-$\lambda$ accuracy）与 Prognostic Horizon (PH)

由 Saxena et al. 2010 提出（✅ 出处已核验，见 §6.1）。

- **定义**：在预测时刻 $t_\lambda$ 处，落在**真实 RUL 的 $\pm\alpha$ 相对锥**内的预测被计为"命中"：
$$y_i\in\big[(1-\alpha)\,y_i^{\text{true}},\ (1+\alpha)\,y_i^{\text{true}}\big]\ \Longleftrightarrow\ \Big|\frac{\hat y_i-y_i^{\text{true}}}{y_i^{\text{true}}}\Big|\le\alpha$$
  其中 $\lambda\in[0,1]$ 是"相对时间指标"，$\lambda=0$ 表示起始时刻、$\lambda=1$ 表示失效时刻；**在 $[t_\lambda, t_E]$ 区间内命中的比例即为 $\alpha$-$\lambda$ 精度**。
- **Prognostic Horizon (PH)**：最早满足"预测进入 $\pm\alpha$ 锥且此后持续保持"的时刻 $t_\alpha$ 与失效时刻 $t_E$ 之差，$\mathrm{PH}=t_E-t_\alpha$，**越大越好（越早给出可信预测越好）**。✅ 相关定义在我抓取到的 [Saxena PHM10 tutorial PDF 片段](https://phmsociety.org/wp-content/uploads/2010/08/Saxena_Prognostics_TutorialPHM10.pdf) 与 [PHM Europe 论文片段](http://www.papers.phmsociety.org/index.php/phme/article/download/1589/554) 中可见（PDF 本体未解析）。
- ⚠️ **SAE（Sum of Absolute Error）与 $\alpha$-$\lambda$ 是两个不同东西**，不要混用：
  - **SAE** 是 IEEE PHM 2012 Challenge（PRONOSTIA）使用的评分，基于**相对误差** $E_r=100\cdot\frac{y^{\text{true}}-\hat y}{y^{\text{true}}}$（%），并配惩罚函数；其**精确公式与阈值我未能从可访问来源核验**，请以 IEEE PHM 2012 Challenge 官方说明 / Nectoux et al. 2012 原文为准。⛔ **本笔记不断言其公式。**
  - **$\alpha$-$\lambda$ 精度** 是 Saxena 2010 指标体系中的"相对锥命中率"。

#### (8) CRPS / 概率预测评分

- *ProPHM Europe 2022* 论文片段明确提到：**"we propose novel metrics to evaluate the accuracy and sharpness of probabilistic RUL prognostics (CRPS and weighted ...)"** — 来源：[phm-europe.org ProPHME22.pdf](https://phm-europe.org/wp-content/uploads/2022/06/ProPHME22.pdf)（🟡 片段级核验）。做区间/分布预测时建议同时报告 CRPS。

### 6.3 指标使用建议（综合，非文献结论）

1. **必报**：RMSE + NASA Score（成对），并**显式写出 $d$ 与 $a_1,a_2$ 约定**。
2. **补报**：MAE、$R^2$（见 §1.1b 对照表格式）。
3. **做区间时**：PICP（校准） + NMPIW/MPIW（锐度） + CRPS（整体），三者缺一不可 —— 只报 PICP 会被"无穷宽区间"刷分。
4. **做早期预警时**：$\alpha$-$\lambda$ 精度 + PH。
5. **报告工程警示**：Score 会被少量高估离群点主导，务必同时给 RMSE，否则结论脆弱。

---

## 7. 开源代码 / 库

| 名称 | URL | 框架 | 实现内容 | 核验状态 |
|---|---|---|---|---|
| **N-CMAPSS_DL**（Mo Hyunho 原作） | https://github.com/mohyunho/N-CMAPSS_DL | Keras/TF (Python 3.10+) | N-CMAPSS DS02 采样器（窗口 50/stride 1/下采样 10）+ GRU+CNN+FC、`deepgrucnnfc`、`transformer`、Mobilenetv2；含 RMSE/NASA Score 全套实验结果表 | ✅ **README 全文核验** |
| **N-CMAPSS_DL**（ka3asagi 扩展） | https://github.com/ka3asagi/N-CMAPSS_DL | Keras/TF | 覆盖 **9 个** N-CMAPSS 子集；多种损失（MSLE/NASAScore/Huber/MSE）；Streamlit 可视化 | ✅ **README 全文核验** |
| **Turbofan-engine-RUL-prediction** | https://github.com/zhmou/Turbofan-engine-RUL-prediction | PyTorch | C-MAPSS RUL 预测，**复现 NTU Xiao-Li Li 组的注意力 RUL 论文**（原论文 PDF: https://personal.ntu.edu.sg/xlli/publication/RULAtt.pdf，⛔ 我抓取返回 406） | 🟡 **仅见仓库描述**（GitHub 搜索结果可见；未打开仓库页） |
| **survml-lstm-rul-prediction** | https://github.com/survml/survml-lstm-rul-prediction | PyTorch | **LSTM 在 NASA C-MAPSS 上的 RUL 预测**，明确说明受 Zheng, Ristovski, Farahat & Gupta (2017) 启发 | 🟡 仅见仓库描述 |
| **NASA-Bearing-Dataset (IMS 镜像)** | https://github.com/Sruthi96200/NASA-Bearing-Dataset | 数据镜像 | IMS-Rexnord 轴承数据（4 轴承，2000 RPM，6000 lbs 载荷，20 kHz，内圈/外圈/滚动体失效） | 🟡 仅见仓库描述 |
| **XJTU-SY 官方数据仓库** | https://github.com/WangBiaoXJTU/xjtu-sy-bearing-datasets | 数据仓库 | 15 个轴承 run-to-failure 数据 + 多镜像下载链接 | ✅ **README 全文核验** |
| **MAPIE**（Model Agnostic Prediction Interval Estimator） | https://github.com/scikit-learn-contrib/MAPIE | scikit-learn 兼容 | **基于保形预测（conformal prediction）的预测区间估计与风险控制**；配合 §2.2 的 conformal RUL 论文使用 | ✅ 仓库页核验（标题逐字："A scikit-learn-compatible library for estimating prediction intervals and controlling risks, based on conformal predictions"）；PyPI: [MAPIE](https://pypi.org/project/MAPIE/) |
| **C-MAPSS 数据（可直接下载）** | https://data.nasa.gov/docs/legacy/CMAPSSData.zip | — | 官方 `CMAPSSData.zip`（12.4 MB，含 FD001–FD004 全套 train/test/RUL） | ✅ **下载链接核验**（data.gov 官方 Resource 条目） |
| **C-MAPSS 数据（Zenodo 镜像，带 DOI）** | https://zenodo.org/records/15346912/files/CMAPSSData.zip?download=1 | — | 同上，**DOI: [10.5281/zenodo.15346912](https://doi.org/10.5281/zenodo.15346912)**，License CC-BY-4.0，Publisher: NASA Diagnostics and Prognostics Group，md5 `79a22f36e80606c69d0e9e4da5bb2b7a` | ✅ **Zenodo 记录页核验**（含 md5 与文件大小） |
| **NASA PCoE 数据仓库（总入口）** | https://ti.arc.nasa.gov/tech/dash/groups/pcoe/prognostic-data-repository/ | — | Turbofan / Milling / Battery / Bearing 等全部 PHM 数据集 | 🟡 被多个已核验来源引用，**未逐字节打开** |
| **RESS 10.1016/j.ress.2017.11.021 参考文献中提到的官方数据条目** | — | — | Saxena, *Turbofan engine degradation simulation data set*, **NASA Ames Prognostics Data Repository**, 2008（即 C-MAPSS 的规范引用格式） | ✅ 题录核验 |
| **`bearings-datasets` (PyPI)** | https://pypi.org/project/bearing-datasets/0.3.0/ | Python 包 | 打包多个轴承数据集（含 PHM09 gearbox 等），便于统一加载 | 🟡 仅见 PyPI 描述 |

> ⚠️ **未验证项**：我**没有**独立确认"NASA 官方 GitHub 组织下有专门的 prognostics 代码仓库"。若需要该链接，请自行核对 `github.com/nasa` 下的实际仓库列表，**不要凭推测引用**。可确认的相关官方资产是 **ProgPy**（NASA 的 prognostics 算法库）——本次**未能核验其 URL**，故不列入上表。

---

## 8. 参考文献（去重汇总，按主题）

### 8.1 经典 DL-RUL
1. Li X., Ding Q., Sun J.-Q. *Remaining useful life estimation in prognostics using deep convolution neural networks.* RESS 172:1–11, 2018. https://doi.org/10.1016/j.ress.2017.11.021 ✅元数据
2. Zheng S., Ristovski K., Farahat A., Gupta C. *Long Short-Term Memory Network for Remaining Useful Life estimation.* IEEE ICPHM 2017:88–95. https://doi.org/10.1109/ICPHM.2017.7998311 ✅元数据
3. Wang J., Wen G., Yang S., Liu Y. *Remaining Useful Life Estimation in Prognostics Using Deep Bidirectional LSTM Neural Network.* PHM-Chongqing 2018. https://doi.org/10.1109/PHM-Chongqing.2018.00184 ✅元数据
4. Babu G. S., Zhao P., Li X.-L. *Deep Convolutional Neural Network Based Regression Approach for Estimation of Remaining Useful Life.* DASFAA 2016, LNCS:214–228. https://doi.org/10.1007/978-3-319-32025-0_14 ✅元数据
5. Zhang Z., Song W., Li Q. *Dual-Aspect Self-Attention Based on Transformer for Remaining Useful Life Prediction (DAST).* IEEE TIM, 2022. https://doi.org/10.1109/TIM.2022.3160561 ✅元数据 (+结构转述)
6. Narwariya J., Malhotra P., Vishnu TV, Vig L., Shroff G. *Graph Neural Networks for Leveraging Industrial Equipment Structure: An application to Remaining Useful Life Estimation.* AAAI Workshop DLGMA'20. https://arxiv.org/abs/2006.16556 ✅全文
7. Luo C. et al. *Remaining Useful Life Prediction for Turbofan Engine using SAE-TCN Model.* CCC 2021 / Aerospace 10(8):715, 2023. https://doi.org/10.3390/aerospace10080715 🟡题录
8. Galchar S., Goel A., Kanu S. *Remaining Useful Life Estimation for Turbofan Engines: A Comparative Study of Classical, CNN, and LSTM Approaches.* arXiv:2604.27234. https://ar5iv.labs.arxiv.org/html/2604.27234 ✅全文

### 8.2 不确定性量化
9. Gal Y., Ghahramani Z. *Dropout as a Bayesian Approximation.* ICML 2016. https://arxiv.org/abs/1506.02142 🟡题录
10. Lakshminarayanan B., Pritzel A., Blundell C. *Simple and Scalable Predictive Uncertainty Estimation using Deep Ensembles.* NeurIPS 2017. https://arxiv.org/abs/1612.01474 🟡题录
11. Kendall A., Gal Y., Cipolla R. *Multi-Task Learning Using Uncertainty to Weigh Losses.* CVPR 2018. https://arxiv.org/abs/1705.07115 🟡题录
12. Vishnu TV, Diksha, Malhotra P., Vig L., Shroff G. *Data-driven Prognostics with Predictive Uncertainty Estimation using Ensemble of Deep Ordinal Regression Models (LSTM-OR).* arXiv:1903.09795. https://arxiv.org/abs/1903.09795 ✅全文
13. Javanmardi A., Hüllermeier E. *Conformal Prediction Intervals for Remaining Useful Lifetime Estimation.* arXiv:2212.14612. https://arxiv.org/abs/2212.14612 🟡摘要
14. *Turbofan Engine RUL Prediction with Reliable Prediction Intervals via LSTM-Based Quantile Regression.* Sensors 26(7):2249. https://www.mdpi.com/1424-8220/26/7/2249 ⛔403（公式片段核验）

### 8.3 迁移 / 域适应
15. Ganin Y. et al. *Domain-Adversarial Training of Neural Networks.* JMLR 17(59):1–35, 2016. https://arxiv.org/abs/1505.07818 🟡题录
16. Joseph M., Lalwani V. *LAMA-Net: Unsupervised Domain Adaptation via Latent Alignment and Manifold Learning for RUL Prediction.* arXiv:2208.08388. https://arxiv.org/abs/2208.08388 ✅全文
17. Akcay S. et al. *Remaining useful lifetime prediction via deep domain adaptation.* RESS 195:106682, 2020. https://doi.org/10.1016/j.ress.2019.106682 ✅元数据
18. Ushakov et al. *RUL predictions for turbofan engine degradation using semi-supervised deep architecture.* RESS 183:240, 2019. https://doi.org/10.1016/j.ress.2018.11.027 ✅元数据

### 8.4 多任务 / 健康阶段 / 自监督
19. Shi J. et al. *A dual-LSTM framework combining change point detection and remaining useful life prediction.* RESS 205:107257, 2021. https://doi.org/10.1016/j.ress.2020.107257 ✅元数据
20. Xia T. et al. *An ensemble framework based on convolutional bi-directional LSTM with multiple time windows for RUL estimation.* Computers in Industry 115:103182, 2020. https://doi.org/10.1016/j.compind.2019.103182 ✅元数据
21. Guo L. et al. *A recurrent neural network based health indicator for remaining useful life prediction of bearings.* Neurocomputing 240:98–109, 2017. https://doi.org/10.1016/j.neucom.2017.02.045 ✅元数据
22. Malhotra P., Vishnu TV, et al. *Multi-sensor prognostics using an unsupervised health index based on LSTM encoder-decoder.* arXiv:1608.06154. https://arxiv.org/abs/1608.06154 ✅被多篇引用
23. *Bearings RUL prediction based on contrastive self-supervised learning.* IFAC-PapersOnLine 56(2), 2023. https://doi.org/10.1016/j.ifacol.2023.10.604 ；HAL: https://hal.science/hal-04632423v1/document 🟡题录
24. Lei Y., Li N., Guo L., Li N., Yan T., Lin J. *Machinery health prognostics: A systematic review from data acquisition to RUL prediction.* MSSP 104:799–834, 2018. https://doi.org/10.1016/j.ymssp.2017.11.016 ✅元数据

### 8.5 数据集
25. Saxena A., Goebel K., Simon D., Eklund N. *Damage propagation modeling for aircraft engine run-to-failure simulation.* PHM08:1–9. https://doi.org/10.1109/PHM.2008.4711414 ✅元数据
26. Arias Chao M., Kulkarni C., Goebel K., Fink O. *Aircraft Engine Run-to-Failure Dataset under Real Flight Conditions for Prognostics and Diagnostics.* Data 6(1):5, 2021. https://doi.org/10.3390/data6010005 ✅元数据+摘要
27. Wang B., Lei Y., Li N., Li N. *A Hybrid Prognostics Approach for Estimating Remaining Useful Life of Rolling Element Bearings.* IEEE Trans. Reliability 69(1):401–412, 2020. https://doi.org/10.1109/TR.2018.2882682 ✅元数据
28. Frederick D. K., DeCastro J. A., Litt J. S. *User's Guide for the Commercial Modular Aero-Propulsion System Simulation (C-MAPSS).* NASA TM 2007-215026, 2007. (N-CMAPSS_DL README 引为 `[1]`) 🟡题录
29. Nectoux P. et al. *PRONOSTIA: An experimental platform for bearings accelerated degradation tests.* IEEE PHM 2012. ✅题录（见 [IEEE TR 10.1109/TR.2018.2882682 参考文献 39](https://api.crossref.org/works/10.1109/TR.2018.2882682)）

### 8.6 评价指标
30. Saxena A., Celaya J., Saha B., Saha S., Goebel K. *Metrics for Offline Evaluation of Prognostic Performance.* IJPHM 1(1), 2010. https://doi.org/10.36001/ijphm.2010.v1i1.1336 ✅文章页
31. Saxena A., Celaya J., Balaban E., Goebel K., Saha B., Saha S., et al. *Metrics for Evaluating Performance of Prognostics Techniques.* PHM08, 2008. ✅题录（引自语 30 参考文献）
32. Ramasso E., Saxena A. *Review and analysis of algorithmic approaches developed for prognostics on CMAPSS dataset.* PHM Society Annual Conf., 2014:1–11. ✅题录
33. Coble J. B., Hines J. W. *Prognostic algorithm categorization with PHM challenge application.* PHM08, 2008. ✅题录
34. Saxena A., Goebel K. *PHM08 Challenge Data Set.* NASA Ames Prognostics Data Repository, 2008. ✅题录

### 8.7 代码库
35. Mo H., Iacca G. *Multi-objective optimization of extreme learning machine for remaining useful life prediction.* EvoApplications 2022:191–206. （N-CMAPSS_DL 的引用来源）🟡题录
36. Taquet V. et al. *MAPIE: an open-source library for distribution-free uncertainty quantification.* arXiv:2207.12274. https://ar5iv.labs.arxiv.org/html/2207.12274 🟡题录

---

## 9. 已知缺口（Gap List — 供后续补齐）

以下条目是本笔记**有意留白**的，因为我在本次会话中无法获取全文，**拒绝编造**：

| 缺口 | 原因 | 补齐路径 |
|---|---|---|
| Li 2018 Deep CNN 的层数/核尺寸/窗口长度/损失函数/原始 RMSE | Elsevier 付费墙 + 沙箱无法下载 PDF | 通过机构 VPN 下载 https://doi.org/10.1016/j.ress.2017.11.021 原文 Table |
| Zheng 2017 LSTM 的层数/隐藏单元/dropout（原文表格） | IEEE 付费墙 | 下载 ICPHM 2017 原文 |
| BiLSTM (Wang 2018) 的完整结构与 RMSE | IEEE 付费墙 | 下载 PHM-Chongqing 2018 原文 |
| CNN-LSTM + attention 的**任一**可核验层栈与 RMSE | 未找到可访问全文 | 优先查 DAST (TIM 2022) 原文；或用 [zhmou 仓库](https://github.com/zhmou/Turbofan-engine-RUL-prediction) 复现 |
| TCN / SAE-TCN 的层数、膨胀率、RMSE | IEEE + MDPI 403 | 下载 CCC 2021 / Aerospace 2023 原文 |
| Transformer / Informer 在 C-MAPSS 上的 RMSE | 仅命中中文期刊摘要 | 检索 Informer 原文（AAAI 2021）+ 各 RUL 应用论文 |
| GNN (Narwariya 2020) 的实验表格 RMSE | arXiv HTML 在结果表前截断 | 读 [arXiv:2006.16556 PDF](https://arxiv.org/pdf/2006.16556) |
| PICP / MPIW / CRPS 的**原始出处**（Khosravi 等） | 未定位到可核验的原始文献 | 检索 Khosravi et al., *Lower Upper Bound Estimation of Confidence Intervals...* |
| IEEE PHM 2012 Challenge 的 SAE / Score 精确公式与阈值 | 未获取官方说明 | 下载 Nectoux et al. 2012 + IEEE PHM 2012 Challenge 官网说明 |
| 3σ / FCM 健康阶段划分的**具体算法与参数** | 未找到可访问全文 | 检索 Shi et al. 2021 RESS 原文 + FCM 聚类文献 |
| 中文经典 DL-RUL 综述的可核验版本 | 检索命中的是本地文件路径（不可访问） | 检索《机械工程学报》/《自动化学报》的 DL-RUL 综述 DOI |
| FEMTO-ST 原始数据官方 URL | 仅见镜像页 | 打开 NASA PCoE "Bearing Data Set" 条目确认 |
| NASA 官方 prognostics 代码仓库（ProgPy） | URL 未核验 | 核对 github.com/nasa 与 progpy 官网 |
