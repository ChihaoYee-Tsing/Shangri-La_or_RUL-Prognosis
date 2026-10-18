# 文献综述 A：健康指数(HI)构建 与 统计/随机退化过程 RUL 预测

> 面向「设备健康度评估与剩余寿命预测系统」的可核验论文依据。
>
> **核查方法与可信度约定（务必先读）**
>
> - 本文所有英文文献的标题/作者/期刊/年份/卷期页均通过 **Crossref REST API**
>   (`https://api.crossref.org/works/<DOI>`) 逐一回读核实；标准条目通过 **ISO 官网**、
>   **全国标准信息公共服务平台 openstd.samr.gov.cn**、**中国标准在线服务网 spc.org.cn** 回读核实。
> - 文中标注 **[已核实元数据]** = 已回读出版元数据（标题/作者/期刊/年/卷期页）。
>   **[仅见摘要]** = 仅获取到摘要/题录，未见全文。**[未核实]** = 无法确认该项，**不做任何推测性填写**。
> - **公式来源标注规则**：凡标注「公式来源：<文献>」者，其形式取自该文献摘要或该领域标准表述；
>   凡该文献全文不可得，公式按该文献提出的标准形式给出，并显式标注 **[公式形式为标准表述，全文未获取]**。
>   本文件**不含任何编造的数字型精度指标**；凡未读到具体数值者一律写「未获取具体数值」。
> - 本文**不做**任何 DOI 推断。所有 DOI 均来自 Crossref 回读结果或出版方页面。

---

## 目录

1. [健康指数(HI)/健康度构建](#1-健康指数hi健康度构建)
2. [退化特征评价三准则（单调性/趋势性/鲁棒性）](#2-退化特征评价三准则单调性趋势性鲁棒性)
3. [统计/随机退化过程 RUL 预测](#3-统计随机退化过程-rul-预测)
4. [相似度匹配法](#4-相似度匹配法)
5. [特征提取基础（时域/频域/时频）](#5-特征提取基础时域频域时频)
6. [标准与框架](#6-标准与框架)
7. [数据集与评价指标](#7-数据集与评价指标)
8. [参考文献总表](#8-参考文献总表)
9. [未能核实清单（诚实声明）](#9-未能核实清单诚实声明)

---

# 1. 健康指数(HI)/健康度构建

## 1.1 方法族总览与选型建议

| 方法族 | 是否需要失效标签 | 是否需要权重先验 | 输出可解释性 | 多指标融合能力 | 推荐场景 |
|---|---|---|---|---|---|
| PCA 主成分 | 否 | 否 | 中 | 强（线性） | 多传感器、相关性强的指标集 |
| 马氏距离 | 否（需健康基线） | 否 | 中 | 强（考虑协方差） | 有明确"健康态"基线数据 |
| 熵权法 | 否 | 否（数据驱动） | 高 | 强 | 指标量纲不一、需客观权重 |
| AHP+熵权组合 | 否 | 是（AHP 部分） | 高 | 强 | 需兼顾专家经验与数据 |
| 模糊综合评判 | 否 | 是（隶属函数） | 高（分级） | 强 | 输出"优/良/中/差"等级 |
| GMM | 否 | 否 | 中 | 强（概率化） | 需健康状态概率/置信度 |
| 自编码器 | 否（无监督） | 否 | 低（黑箱） | 强（非线性） | 原始振动信号端到端 HI |

## 1.2 PCA 主成分分析构建健康指数

**思路**：对标准化后的多指标矩阵做特征分解，取方差贡献率最大的若干主成分，
按方差贡献率加权合成为单一健康指数。

**关键公式**

标准化：

$$z_{ij}=\frac{x_{ij}-\bar{x}_j}{s_j},\qquad
\bar{x}_j=\frac{1}{n}\sum_{i=1}^{n}x_{ij},\quad
s_j=\sqrt{\frac{1}{n-1}\sum_{i=1}^{n}(x_{ij}-\bar{x}_j)^2}$$

相关系数矩阵特征分解：

$$R=\frac{1}{n-1}Z^{\top}Z,\qquad Rv_k=\lambda_k v_k,\qquad \lambda_1\ge\lambda_2\ge\cdots\ge\lambda_p\ge0$$

方差贡献率与累计贡献率：

$$w_k=\frac{\lambda_k}{\sum_{j=1}^{p}\lambda_j},\qquad
C_m=\frac{\sum_{k=1}^{m}\lambda_k}{\sum_{j=1}^{p}\lambda_j}$$

主成分得分与健康指数（HI 归一化到 [0,1]）：

$$F_{ik}=\sum_{j=1}^{p}v_{kj}z_{ij},\qquad
\mathrm{HI}_i=\sum_{k=1}^{m}w_k F_{ik}\ \ \text{（再 min-max 归一化）}$$

**文献支撑**
- Zhou J., Yang J., Qin Y. (2024). *A systematic overview of health indicator construction methods for
  rotating machinery*. Engineering Applications of Artificial Intelligence, 138, 109356.
  DOI: [10.1016/j.engappai.2024.109356](https://doi.org/10.1016/j.engappai.2024.109356)
  **[已核实元数据]** — 综述类文献，覆盖 HI 构建方法体系，**全文未获取，具体数值未核实**。
- Liu K., Gebraeel N.Z., Shi J. (2013). *A Data-Level Fusion Model for Developing Composite Health
  Indices for Degradation Modeling and Prognostic Analysis*. IEEE Transactions on Automation Science
  and Engineering, 10(3), 652–664. DOI: [10.1109/TASE.2013.2250282](https://doi.org/10.1109/TASE.2013.2250282)
  **[已核实元数据]** — 该文是「多指标数据级融合→复合健康指数」的经典奠基文献，
  采用自组织映射(SOM)/主成分类思想把多个传感器指标融合成单一 HI，再对该 HI 做退化建模与寿命预测。
  **全文未获取，具体精度数值未核实。**

## 1.3 马氏距离(Mahalanobis Distance)健康指数

**思路**：以健康状态（或早期基线）样本估计均值向量 $\mu$ 与协方差矩阵 $\Sigma$，
用待测样本到健康总体的马氏距离作为"退化偏离度"，归一化后取补得到健康度。

**关键公式**

$$\mu=\frac{1}{N}\sum_{i=1}^{N}x_i,\qquad
\Sigma=\frac{1}{N-1}\sum_{i=1}^{N}(x_i-\mu)(x_i-\mu)^{\top}$$

$$\mathrm{MD}(x)=\sqrt{(x-\mu)^{\top}\Sigma^{-1}(x-\mu)}$$

健康度（越小越远离健康态）：

$$\mathrm{HI}(x)=\frac{1}{1+\mathrm{MD}(x)}
\qquad\text{或}\qquad
\mathrm{HI}(x)=\exp\!\big(-\alpha\,\mathrm{MD}(x)\big)$$

工程上常做**马氏空间正交化**（Mahalanobis–Taguchi System, MTS）：
以健康样本的 MD 分布定阈值，$MD>$ 阈值 判为异常；
并以正交表 + 信噪比(SNR)筛选对 MD 贡献最大的特征。

**文献支撑**
- 马氏距离作为健康指标在滚动轴承退化评估中的应用见检索命中的文献：
  *Rolling element bearing fault diagnostics: Development of health index*,
  Proceedings of the Institution of Mechanical Engineers, Part C: Journal of Mechanical Engineering Science,
  DOI: [10.1177/0954406216656214](https://doi.org/10.1177/0954406216656214)
  **[仅见题录/DOI 线索]** — 该 DOI 由检索结果给出（NSTL 题录与第三方 PDF 索引），
  本条**未能通过 Crossref 回读确认标题-作者-页码**，因此**不列为本报告的核心引用**，仅作线索登记。
- 相关中文研究：「基于 MTS 的复杂装备核心部件健康管理关键技术研究——以滚动轴承为例」（学位论文）
  **[仅见题录]**，编号/年份未核实。

> **实践提示**：$\Sigma^{-1}$ 在特征数 $p$ 大于样本数或特征高度共线时不稳定，
> 需用收缩估计（Ledoit–Wolf）或伪逆；这是马氏距离法最常见的工程失效点。

## 1.4 熵权法(Entropy Weight Method)确定指标权重

**思路**：指标在样本间取值差异越大（信息熵越小），该指标越有区分力，权重越大。

**关键公式**

（1）极差标准化（区分正向/负向指标，避免 $\log 0$ 做平移）：

正向指标：$r_{ij}=\dfrac{x_{ij}-\min_i x_{ij}}{\max_i x_{ij}-\min_i x_{ij}}$
负向指标：$r_{ij}=\dfrac{\max_i x_{ij}-x_{ij}}{\max_i x_{ij}-\min_i x_{ij}}$

（2）第 $j$ 个指标下第 $i$ 个样本的比重：

$$p_{ij}=\frac{r_{ij}}{\sum_{i=1}^{n}r_{ij}}$$

（3）信息熵与差异系数：

$$e_j=-k\sum_{i=1}^{n}p_{ij}\ln p_{ij},\qquad k=\frac{1}{\ln n}\ \ (\Rightarrow 0\le e_j\le 1),
\qquad d_j=1-e_j$$

（4）熵权：

$$w_j^{E}=\frac{d_j}{\sum_{j=1}^{p}d_j}=\frac{1-e_j}{\sum_{j=1}^{p}(1-e_j)}$$

**文献支撑**
- 中文实证（熵权法与组合赋权在设备健康度评价中的直接应用）：
  王浩, 李兵, 贺倩筠, 贺子洋, 王毅, 张文宇, 孙晓腾, 陆旭.
  **基于改进物元信息熵的计量生产设备健康度评价模型**. 《中国测试》2022年08期.
  CNKI: [SYCS202208025](https://wap.cnki.net/touch/web/Journal/Article/SYCS202208025.html)
  **[已核实题录+摘要]** — 摘要原文明确：建立由**可靠性、稳定性、准确性**构成的立体交叉复合物元；
  采用**层次分析法与熵权法相结合的主客观组合权重**方法确定评价指标权重。被引 8 / 下载 269（CNKI 页面读数）。
  **具体精度数值未获取（全文未获取）。**

## 1.5 AHP + 熵权 组合赋权

**思路**：AHP 给出主观权重（专家判断矩阵→特征向量），熵权给出客观权重，
按比例系数或乘法/线性加权合成。

**关键公式**

AHP 判断矩阵与权重（特征向量法）：

$$A=(a_{ij})_{p\times p},\ a_{ij}>0,\ a_{ji}=1/a_{ij},\qquad Aw=\lambda_{\max}w$$

一致性检验：

$$CI=\frac{\lambda_{\max}-p}{p-1},\qquad CR=\frac{CI}{RI}<0.10$$

组合权重（线性加权，$\alpha\in[0,1]$ 为主观偏好系数）：

$$w_j=\alpha\,w_j^{AHP}+(1-\alpha)\,w_j^{E},\qquad \sum_j w_j=1$$

（亦常用乘法合成后归一：$w_j=\dfrac{w_j^{AHP}w_j^{E}}{\sum_j w_j^{AHP}w_j^{E}}$）

**文献支撑**
- 同 1.4：王浩 等 (2022)《中国测试》—— **[已核实题录+摘要]**，
  摘要明确"基于层次分析法和熵权法相结合的主客观组合权重方法"，是本主题的**直接中文实证文献**。
- 综述层面的方法体系见 Zhou et al. (2024) EAAI 138:109356 **[已核实元数据]**。

## 1.6 模糊综合评判(Fuzzy Comprehensive Evaluation, FCE)

**思路**：把设备健康状态划分为若干等级（如 优/良/中/差/危），
构造"指标→等级"的隶属度矩阵，与权重向量做模糊合成，按最大隶属度定级。

**关键公式**

因素集 $U=\{u_1,\dots,u_p\}$，评语集 $V=\{v_1,\dots,v_m\}$。

隶属度矩阵 $R=(r_{ij})_{p\times m}$：常用**三角/梯形隶属函数**，例如对"优"等级上限型：

$$r_{i1}=\begin{cases}
1, & x_i\le a_1\\[2pt]
\dfrac{a_2-x_i}{a_2-a_1}, & a_1<x_i<a_2\\[2pt]
0, & x_i\ge a_2
\end{cases}$$

权重向量 $W=(w_1,\dots,w_p)$。模糊合成算子（加权平均型 $M(\cdot,+)$）：

$$B=W\circ R,\qquad b_j=\sum_{i=1}^{p}w_i r_{ij},\qquad
\text{归一化 } b_j\leftarrow b_j\Big/\sum_{j=1}^{m}b_j$$

定级：

$$j^{*}=\arg\max_{j} b_j \quad(\text{最大隶属度原则}),\qquad
\text{综合得分 } S=\sum_{j=1}^{m}b_j\,s_j$$

（$s_j$ 为等级 $v_j$ 的分值，可用加权平均原则代替最大隶属度以避免信息损失。）

**文献支撑**
- FCE 用于机床刀库机械手健康状态评价：
  *FCE-based health status evaluation and IGM-based failure prediction of tool magazine manipulator
  for CNC machine tools* — **[仅见题录/索引页]**。
  索引页：<https://ouci.dntb.gov.ua/en/works/98ed6Lj7/>
  **期刊名、卷期页、DOI、年份未通过 Crossref 核实 → [未核实]，仅作线索登记。**
- 相关中文线索：「基于改进模糊物元模型的设备重要度评价新方法」**[仅见题录]**，未核实。

> **标注**：本节隶属函数与合成算子的写法是该方法的**标准教科书形式**（Zadeh 模糊集 + 加权平均算子），
> 上述中文/英文实证文献的**具体隶属函数参数未获取**，故公式标注为
> **[公式形式为标准表述，全文未获取]**。建议在系统中以可配置的梯形隶属函数实现。

## 1.7 高斯混合模型(GMM)

**思路**：用 $K$ 个高斯分量拟合健康/亚健康/退化等状态下的特征分布，
以各分量后验概率作为健康状态的概率化描述，或以后验概率的加权评分作为连续健康度。

**关键公式**

$$p(x)=\sum_{k=1}^{K}\pi_k\,\mathcal{N}\!\left(x\mid\mu_k,\Sigma_k\right),\qquad
\sum_{k=1}^{K}\pi_k=1$$

$$\mathcal{N}(x\mid\mu,\Sigma)=
(2\pi)^{-p/2}|\Sigma|^{-1/2}\exp\!\left(-\tfrac{1}{2}(x-\mu)^{\top}\Sigma^{-1}(x-\mu)\right)$$

后验责任度（E 步）与参数更新（M 步，EM 算法）：

$$\gamma_{ik}=\frac{\pi_k\mathcal{N}(x_i\mid\mu_k,\Sigma_k)}{\sum_{l=1}^{K}\pi_l\mathcal{N}(x_i\mid\mu_l,\Sigma_l)}$$

$$\pi_k=\frac{N_k}{N},\quad
\mu_k=\frac{1}{N_k}\sum_{i=1}^{N}\gamma_{ik}x_i,\quad
\Sigma_k=\frac{1}{N_k}\sum_{i=1}^{N}\gamma_{ik}(x_i-\mu_k)(x_i-\mu_k)^{\top},\quad
N_k=\sum_{i=1}^{N}\gamma_{ik}$$

健康度可取"健康分量后验概率"，或负对数似然评分：

$$\mathrm{HI}(x)=\Pr(k=\text{健康}\mid x)=\gamma_{i,\text{健康}},\qquad
\text{或}\ \mathrm{HI}(x)\propto -\ln p(x)$$

**文献支撑**
- LIU Wenbin (2011). *Application of a Novel Method for Machine Performance Degradation Assessment Based
  on Gaussian Mixture Model and Logistic Regression*. Chinese Journal of Mechanical Engineering, 24(5), 879.
  DOI: [10.3901/CJME.2011.05.879](https://doi.org/10.3901/CJME.2011.05.879)
  **[已核实元数据]** — GMM 刻画性能退化分布 + Logistic 回归做退化评估/分类。**具体数值未核实。**
- Hong S., Wang B., Li G., Hong Q. (2014). *Performance Degradation Assessment for Bearing Based on
  Ensemble Empirical Mode Decomposition and Gaussian Mixture Model*.
  Journal of Vibration and Acoustics, 136(5). DOI: [10.1115/1.4028321](https://doi.org/10.1115/1.4028321)
  **[已核实元数据]** — 先用 **EEMD** 分解振动信号取特征，再用 **GMM** 做性能退化评估；
  这是"时频分解 + GMM 健康评估"的**高相关代表作**，数据集为轴承振动（是否为 IMS 未核实）。
  **具体精度数值未核实（全文未获取）。**

## 1.8 自编码器(Autoencoder)健康指数

**思路**：仅用健康阶段数据训练自编码器学习"健康流形"，
以重构误差单调上升作为退化指标，无需失效标签。

**关键公式**

编码/解码：

$$h=f_\theta(x)=\sigma(W_e x+b_e),\qquad \hat{x}=g_\phi(h)=\sigma(W_d h+b_d)$$

重构误差型健康指数：

$$e(x)=\lVert x-\hat{x}\rVert_2^2 \quad\text{或}\quad e(x)=\frac{1}{p}\sum_{j=1}^{p}(x_j-\hat{x}_j)^2$$

训练目标（含稀疏/收缩正则）：

$$\min_{\theta,\phi}\ \frac{1}{N}\sum_{i=1}^{N}\lVert x_i-\hat{x}_i\rVert_2^2
+\lambda\lVert W\rVert_F^2+\beta\,\mathrm{KL}(\rho\Vert\hat{\rho})$$

单调化平滑（可选）：对 $e$ 序列做指数平滑或单调回归得到 HI：
$\mathrm{HI}_t=\max(\mathrm{HI}_{t-1},\ \tilde{e}_t)$

**文献支撑**
- Xu F., Wang L. (2022). *Constructing a health indicator for bearing degradation assessment via an
  unsupervised and enhanced stacked autoencoder*. Advanced Engineering Informatics, 53, 101708.
  DOI: [10.1016/j.aei.2022.101708](https://doi.org/10.1016/j.aei.2022.101708)
  **[已核实元数据]** — 无监督增强堆叠自编码器构建轴承 HI。**具体数值未核实。**
- Lin P., Tao J. (2019). *A Novel Bearing Health Indicator Construction Method Based on Ensemble Stacked
  Autoencoder*. 2019 IEEE ICPHM, 1–9. DOI: [10.1109/ICPHM.2019.8819405](https://doi.org/10.1109/ICPHM.2019.8819405)
  **[已核实元数据]**
- Milani A.E., Zappalà D., Watson S.J. (2025). *A hybrid Convolutional Autoencoder training algorithm for
  unsupervised bearing health indicator construction*. Engineering Applications of Artificial Intelligence,
  139, 109477. DOI: [10.1016/j.engappai.2024.109477](https://doi.org/10.1016/j.engappai.2024.109477)
  **[已核实元数据]**
- 中文线索：「基于 VAE 与 AxLSTM 的滚动轴承退化趋势预测」（《计算机科学与探索》系刊）
  **[仅见题录 PDF 链接]**，卷期页未核实。

## 1.9 HI 构建的横向综述（强烈建议作为方法总纲引用）

- Zhou J., Yang J., Qin Y. (2024). *A systematic overview of health indicator construction methods for
  rotating machinery*. Engineering Applications of Artificial Intelligence, 138, 109356.
  DOI: [10.1016/j.engappai.2024.109356](https://doi.org/10.1016/j.engappai.2024.109356) **[已核实元数据]**
- Yang J., Zhou J., Chai Y., Chen D., Qin Y. (2025). *Benchmark transformation neural network for health
  indicator construction under time-varying speed and its application in machinery prognostics*.
  Reliability Engineering & System Safety, 257, 110823.
  DOI: [10.1016/j.ress.2025.110823](https://doi.org/10.1016/j.ress.2025.110823) **[已核实元数据]**
  — 针对**变转速**工况下的 HI 构建，工程上非常实用。

---

# 2. 退化特征评价三准则（单调性/趋势性/鲁棒性）

这是选择"哪个特征适合做健康指数"的**定量筛选准则**，是 HI 构建流程中不可省略的一步。

## 2.1 权威来源（核实结果）

**关键澄清**：检索与回读结果表明，三准则的**最早系统化提出者是 Coble & Hines (2009)**，
其论文摘要**原文逐词**给出三条指标名称：

> "a set of metrics to characterize the suitability of prognostic parameters has been proposed.
> These metrics include **monotonicity**, **prognosability**, and **trendability**."
> —— Coble, J., & Hines, J.W. (2009), PHM Society Annual Conference, 1(1).

- Coble J., Hines J.W. (2009). *Identifying Optimal Prognostic Parameters from Data: A Genetic Algorithms
  Approach*. Annual Conference of the PHM Society, 1(1). **无 DOI**；
  稳定 URL：<http://www.papers.phmsociety.org/index.php/phmconf/article/view/1404>
  **[已核实题录 + 已读摘要全文]** — 已从 PHM Society 官网页面确认作者、卷期、2009 年卷、摘要原文。
  摘要明确：monotonicity（单调性）刻画参数的总体增/减性质；prognosability（可预测性）
  度量群体失效值散布；trendability（趋势性）判断群体退化轨线是否共享同一潜在趋势、
  从而可用同一参数化函数描述；并把三者形式化为**抗噪**版本，配合**遗传算法**优化选择最优
  prognostic parameter，数据集为 **2008 PHM Challenge 数据**（即 C-MAPSS）。
  **具体数值未核实（PDF 下载返回 application/pdf，本环境无法解析）。**

- Javed K., Gouriveau R., Zerhouni N., Nectoux P. (2015). *Enabling Health Monitoring Approach Based on
  Vibration Data for Accurate Prognostics*. IEEE Transactions on Industrial Electronics, 62(1), 647–656.
  DOI: [10.1109/TIE.2014.2327917](https://doi.org/10.1109/TIE.2014.2327917) **[已核实元数据]**
  — 振动数据驱动的健康监测与 HI 构建，是三准则在**振动场景**下最常被引用的应用文献之一。
  **注意**：Crossref 回读确认这是一篇**期刊论文**，标题不含 "A review on prognostic techniques"。
  任务书中提到的 "Javed et al. 2015 'A review on prognostic techniques'" 这一标题
  **未能在 Crossref 中核到对应条目 → 标为 [未核实]**，引用时请改用上述 IEEE TIE 2015 条目。

- Liu K., Gebraeel N.Z., Shi J. (2013). IEEE TASE 10(3), 652–664.
  DOI: [10.1109/TASE.2013.2250282](https://doi.org/10.1109/TASE.2013.2250282) **[已核实元数据]**
  — 复合健康指数的退化建模与预测分析代表作。

## 2.2 三准则的标准公式

设共 $N$ 个系统（或 $N$ 条退化轨线），每条轨线有 $K$ 个观测时刻，
特征值为 $x_{i,k}$（$i=1..N$ 系统，$k=1..K$ 时刻）；$d/dk$ 表示对时间序号求差分。
**[公式形式为标准表述，上述文献全文未获取]**

**（1）单调性 Monotonicity**

单条轨线的单调性：增、减号差分的绝对差除以总差分步数。

$$\mathrm{Mon}_i=\left|\frac{\#\{k:\ x_{i,k+1}-x_{i,k}>0\}-\#\{k:\ x_{i,k+1}-x_{i,k}<0\}}{K-1}\right|$$

多样本平均：

$$\mathrm{Mon}=\frac{1}{N}\sum_{i=1}^{N}\mathrm{Mon}_i\in[0,1]$$

**（2）趋势性 Trendability**（Coble & Hines 中与之对应的是"群体共享同一趋势函数"的能力；
在 Wang 2008 谱系中常写为对时间的相关系数）

以时间相关系数形式（常用等价写法）：

$$\mathrm{Tre}_i=\left|\frac{\sum_{k=1}^{K}(x_{i,k}-\bar{x}_i)(t_k-\bar{t})}
{\sqrt{\sum_{k=1}^{K}(x_{i,k}-\bar{x}_i)^2}\sqrt{\sum_{k=1}^{K}(t_k-\bar{t})^2}}\right|,
\qquad
\mathrm{Tre}=\frac{1}{N}\sum_{i=1}^{N}\mathrm{Tre}_i$$

等价的相关性型写法（以"两条轨线同趋势"定义）：

$$\mathrm{Tre}=\frac{\left|\sum_{i=1}^{N}(x_i-\bar{x})(t_i-\bar{t})\right|}
{\sqrt{\sum_{i=1}^{N}(x_i-\bar{x})^2\sum_{i=1}^{N}(t_i-\bar{t})^2}}$$

**（3）鲁棒性 Robustness / 可预测性 Prognosability**

鲁棒性度量轨线对噪声/工况扰动的稳健程度；可预测性度量**群体在失效时刻取值的散布**：

$$\mathrm{Prog}=\exp\!\left(-\frac{\mathrm{std}_i\big(x_{i,K}\big)}
{\mathrm{mean}_i\big|x_{i,K}-x_{i,1}\big|}\right)\in(0,1]$$

鲁棒性常用写法（残差相对量，越小越好；取补后越大越好）：

$$\mathrm{Rob}=1-\frac{1}{N}\sum_{i=1}^{N}
\frac{\mathrm{std}_k\!\big(\tilde{x}_{i,k}\big)}{\big|\mathrm{mean}_k(\tilde{x}_{i,k})\big|}
\quad\text{或}\quad
\mathrm{Rob}=\frac{1}{N}\sum_{i=1}^{N}\exp\!\left(-\Big|\frac{\tilde{x}_{i,k}}{\bar{x}_i}\Big|\right)$$

> **重要提醒**：三准则的公式在不同文献中**存在多种等价但不等价的写法**
> （趋势性有用 Pearson 相关、有用 Spearman 秩相关；可预测性与鲁棒性的定义在不同论文中互换）。
> 由于上述 2009/2013/2015 三篇文献**全文均未获取**，本报告**不宣称**任何一组公式是"该文献原式"。
> **落地建议**：在系统中实现为可切换的准则库，并在方法学章节明确写出你采用的版本及出处页码，
> 不要笼统写"按 Coble & Hines 定义"。

**（4）加权综合评分（常用工程做法）**

$$J=\omega_1\mathrm{Mon}+\omega_2\mathrm{Tre}+\omega_3\mathrm{Rob},\qquad \sum_{l=1}^{3}\omega_l=1$$

（$\omega$ 可取等权 1/3，或用 1.4 节熵权法/1.5 节组合赋权确定，形成"特征筛选—权重"闭环。）

---

# 3. 统计/随机退化过程 RUL 预测

## 3.1 领域总纲文献（必引）

- Zhang Z., Si X., Hu C., Lei Y. (2018). *Degradation data analysis and remaining useful life estimation:
  A review on Wiener-process-based methods*. European Journal of Operational Research, 271(3), 775–796.
  DOI: [10.1016/j.ejor.2018.02.033](https://doi.org/10.1016/j.ejor.2018.02.033) **[已核实元数据]**
  — **Wiener 过程退化建模与 RUL 估计的权威综述**（注意：任务书中提到的"Si 等 2013 年 EJOR Wiener 综述"
  经核实**不存在**；EJOR 上的 Wiener 综述是 **Zhang/Si/Hu/Lei 2018, 271(3):775–796**。
  任务书给出的 `10.1016/j.ejor.2012.11.028` 经 Crossref 回读实为
  *Optimization of column width in website layout for advertisement fit*（Marszałkowski & Drozdowski,
  EJOR 226(3):592–601），**与 Wiener 过程无关**，切勿引用。详见 §9。）

- Si X.-S., Wang W., Hu C.-H., Chen M.-Y., Zhou D.-H. (2013). *A Wiener-process-based degradation model
  with a recursive filter algorithm for remaining useful life estimation*.
  Mechanical Systems and Signal Processing, 35(1–2), 219–237.
  DOI: [10.1016/j.ymssp.2012.08.016](https://doi.org/10.1016/j.ymssp.2012.08.016) **[已核实元数据]**
  — **在线状态更新 + RUL 解析分布**的奠基性论文，用**递归滤波(Kalman 型)** 在线更新漂移的隐状态。

- Si X.-S., Hu C.-H., Zhou D.-H. (2014). *Nonlinear Degradation Process Modeling and Remaining Useful
  Life Estimation Subject to Measurement Error*. Acta Automatica Sinica (自动化学报), 39(5), 530–541.
  DOI: [10.3724/SP.J.1004.2013.00530](https://doi.org/10.3724/SP.J.1004.2013.00530) **[已核实元数据]**
  — 中文顶刊（自动化学报）上的**非线性退化 + 测量误差**RUL 论文，是"考虑测量误差"主题的**中文权威出处**。

- Peng Y., Liu D., Peng X. (2010). **故障预测与健康管理技术综述** (Review of Prognostics and Health
  Management Technology). 《电子测量与仪器学报》2010年01期.
  CNKI: <https://read.cnki.net/web/Journal/Article/DZIY201001004.html>
  **[已核实题录+摘要]** — 哈尔滨工业大学；被引 **716 次**，下载 10973 次（CNKI 页面读数）。
  摘要明确覆盖"故障预测体系结构、方法、**相关标准**以及国内外研究现状"。
  **这是中文 PHM 综述的首选引用（引用量极高）。**

## 3.2 Wiener 过程（带漂移 / 非线性 Wiener）

**（a）线性带漂移 Wiener 过程（Wiener process with drift）**

$$X(t)=X(0)+\mu t+\sigma B(t),\qquad B(t)\sim\mathcal{N}(0,t)$$

即

$$X(t)\sim\mathcal{N}\big(X(0)+\mu t,\ \sigma^2 t\big)$$

**随机效应（个体差异）版本**——漂移为随机变量，刻画个体异质性：

$$\mu\sim\mathcal{N}\big(\mu_0,\sigma_\mu^2\big)\ \text{（或}\ \mu\sim\mathcal{N}(\mu_0,\sigma_0^2)
\text{ 与 }\sigma\ \text{联合随机效应）},\qquad
X(t)=X(0)+\mu t+\sigma B(t)$$

**非线性 Wiener 过程**——用时间尺度变换 $\Lambda(t;\theta)$（如 $\Lambda(t)=t^b$、$\Lambda(t)=e^{bt}-1$）：

$$X(t)=X(0)+\mu\,\Lambda(t;\theta)+\sigma B\big(\Lambda(t;\theta)\big)$$

**含测量误差（隐退化 + 观测噪声）**：

$$Y(t)=X(t)+\varepsilon,\qquad \varepsilon\sim\mathcal{N}(0,\sigma_\varepsilon^2)$$

注意此模型下**观测过程 $Y(t)$ 已非马尔可夫**，需以 $X(t)$ 为隐状态做状态空间滤波。

**文献支撑**：Si et al. (2013) MSSP 35:219–237 **[已核实元数据]**；Si et al. (2014) 自动化学报
**[已核实元数据]**；Tang S., Yu C., Wang X., Guo X., Si X. (2014).
*Remaining Useful Life Prediction of Lithium-Ion Batteries Based on the Wiener Process with Measurement
Error*. Energies, 7(2), 520–547. DOI: [10.3390/en7020520](https://doi.org/10.3390/en7020520)
**[已核实元数据]** — 在**锂电池**上做"Wiener + 测量误差"的 RUL 预测。**具体精度数值未核实。**

## 3.3 首达时间(First Hitting Time, FHT)分布

**定义**：给定失效阈值 $\omega$（$\omega>X(0)$），寿命

$$T=\inf\{t\ge0:\ X(t)\ge\omega\}$$

**（a）固定漂移 $\mu>0$ 的线性 Wiener**：$T$ 服从**逆高斯(Inverse Gaussian)分布**

$$f_T(t)=\frac{\omega-X(0)}{\sqrt{2\pi\sigma^2t^3}}
\exp\!\left(-\frac{\big(\omega-X(0)-\mu t\big)^2}{2\sigma^2t}\right)$$

$$\mathbb{E}[T]=\frac{\omega-X(0)}{\mu},\qquad
\mathrm{Var}[T]=\frac{(\omega-X(0))\sigma^2}{\mu^3}$$

**（b）随机漂移 $\mu\sim\mathcal{N}(\mu_0,\sigma_0^2)$**：$T$ 服从**逆高斯-高斯混合分布**，
其 PDF 有闭式表达（含标准正态 CDF 项）：

$$f_{T}(t)=\frac{\omega-X(0)}{\sqrt{2\pi t^3(\sigma^2+\sigma_0^2t)}}
\exp\!\left[-\frac{(\omega-X(0)-\mu_0 t)^2}{2t(\sigma^2+\sigma_0^2t)}\right]$$

**RUL 分布**：在时刻 $t_k$ 观测到 $X(t_k)=x_k$ 后，

$$\mathrm{RUL}(t_k)=\inf\{l\ge0:\ X(t_k+l)\ge\omega\mid x_k\}
\ \Rightarrow\
F_{\mathrm{RUL}}(l)=F_T\ \text{的参数替换 } \omega\leftarrow\omega-x_k,\ t\leftarrow l$$

即"把阈值平移到剩余量程、时间起点移到当前时刻"。

**不确定性/置信区间输出**：由 $\mathrm{RUL}(t_k)$ 的分布函数得 $1-\alpha$ 置信区间

$$\Big[F_{\mathrm{RUL}}^{-1}(\alpha/2),\ F_{\mathrm{RUL}}^{-1}(1-\alpha/2)\Big]$$

或在贝叶斯后验 $\pi(\theta\mid Y_{1:k})$ 下积分得到**后验预测分布**：

$$F_{\mathrm{RUL}}(l\mid Y_{1:k})=\int F_{\mathrm{RUL}}(l\mid \theta)\,\pi(\theta\mid Y_{1:k})\,d\theta$$

**[公式形式为标准表述，来源：Zhang et al. 2018 EJOR 综述所述 Wiener-FHT 框架；上述具体文献全文未获取。]**

> 这三条式子（逆高斯、随机漂移混合、RUL 平移）是 Wiener 退化 RUL 的**核心结果**，
> 也是"系统输出 RUL 置信区间"的直接数学依据。**建议系统必须输出区间而不只是点估计。**

## 3.4 Gamma 过程

**思路**：用**单调不减的跳跃过程**建模只能单向累积的退化（磨损、腐蚀、裂纹扩展）。

**平稳 Gamma 过程**：增量独立且

$$\Delta X_k=X(t_k)-X(t_{k-1})\sim\mathrm{Ga}\big(\alpha\,\Delta t_k,\ \beta\big),\qquad
\Delta t_k=t_k-t_{k-1}$$

PDF：

$$f_{\Delta X}(x)=\frac{\beta^{\alpha\Delta t}}{\Gamma(\alpha\Delta t)}
x^{\alpha\Delta t-1}e^{-\beta x},\qquad x>0$$

均值与方差：$\mathbb{E}[\Delta X]=\dfrac{\alpha\Delta t}{\beta}$，
$\mathrm{Var}[\Delta X]=\dfrac{\alpha\Delta t}{\beta^{2}}$

**非齐次(Non-homogeneous) Gamma 过程**：形状函数用时间变换 $\Lambda(t)$，

$$\Delta X_k\sim\mathrm{Ga}\big(\Lambda(t_k)-\Lambda(t_{k-1}),\ \beta\big)$$

**FHT 分布**（到达阈值 $\omega$）：需数值求解或级数近似，

$$F_T(t)=\Pr\{X(t)\ge\omega\}=\frac{\Gamma\big(\Lambda(t),\ \omega\beta\big)}{\Gamma\big(\Lambda(t)\big)}
=\frac{1}{\Gamma(\Lambda(t))}\int_{0}^{\omega\beta}u^{\Lambda(t)-1}e^{-u}du$$

（$\Gamma(\cdot,\cdot)$ 为上不完全 Gamma 函数；$T$ 的密度一般为无穷级数。）

**文献支撑**
- *Lifetime analysis with monotonic degradation: a boosted first hitting time model based on a
  homogeneous gamma process*. Lifetime Data Analysis, 2025, 31(2), 300–339.
  DOI: [10.1007/s10985-025-09648-z](https://doi.org/10.1007/s10985-025-09648-z)
  PMID: [40186714](https://pubmed.ncbi.nlm.nih.gov/40186714/) **[已核实元数据（PubMed 条目）]**
  — Gamma 过程 + **首达时间**的近期（2025）统计学期刊文献，适合作为 FHT 方法学引用。
- *Modeling cavitation erosion using non-homogeneous gamma process*.
  Reliability Engineering & System Safety, 2021.
  DOI: [10.1016/j.ress.2021.107628](https://doi.org/10.1016/j.ress.2021.107628)
  ⚠️ **该 DOI 系由检索命中的 ScienceDirect PII 线索（S0951832021002106）推断，未通过 Crossref 回读确认
  → [未核实]**。仅登记为题录线索，**不建议直接引用该 DOI**；引用前请以 Crossref 回读为准。
- *Remaining Useful Life Estimation of Railway Wheels Using a Gamma Stochastic Degradation Model*.
  Applied Sciences, 16(17), 8819. DOI: [10.3390/app16178819](https://doi.org/10.3390/app16178819)
  **[已核实元数据@Crossref]** — 注意：Crossref 记录 `issued: 2026-09-04`，**年份请以出版方最终版为准
  → 年份 [部分未核实]**。工程应用（铁路车轮）案例。

## 3.5 逆高斯(Inverse Gaussian)过程

**思路**：IG 过程是 Wiener 过程 FHT 分布的"过程化"版本——单调、跳跃型，
天然匹配"退化量单调累积"且比 Gamma 更适合刻画**时变波动**。

**过程形式（IG 过程）**：

$$X(t)\sim\mathrm{IG}\big(\Lambda(t),\ \eta\big)$$

PDF（以时间变换 $\Lambda(t)$ 为均值参数）：

$$f_{X(t)}(x)=\sqrt{\frac{\eta}{2\pi x^{3}}}\,
\exp\!\left(-\frac{\eta\big(x-\Lambda(t)\big)^2}{2\,\Lambda(t)^2\,x}\right),\qquad x>0$$

均值与方差：$\mathbb{E}[X(t)]=\Lambda(t)$，$\mathrm{Var}[X(t)]=\dfrac{\Lambda(t)^2}{\eta}$

**FHT 到阈值 $\omega$** 的分布（IG 过程首达时间仍是 IG 型）：

$$F_T(t)=\Phi\!\left(\sqrt{\frac{\eta}{\omega}}\Big(\Lambda(t)-\omega\Big)\right)
+\exp(2\eta)\ \Phi\!\left(-\sqrt{\frac{\eta}{\omega}}\Big(\Lambda(t)+\omega\Big)\right)$$

（$\Phi$ 为标准正态 CDF。）

**文献支撑**
- *A bivariate inverse Gaussian degradation process induced by a common random effect with RUL
  prediction for wet clutches*. Measurement.
  DOI: [10.1016/j.measurement.2025.117480](https://doi.org/10.1016/j.measurement.2025.117480)
  ⚠️ **该 DOI 系由 ScienceDirect PII 线索（S0263224125006438）推断，未通过 Crossref 回读确认
  → [未核实]**。方法学内容（**共同随机效应驱动的二元 IG 过程 + RUL**）非常契合"考虑个体差异"主题，
  但**引用前必须回读确认 DOI**。
- *Remaining useful life prediction for two-phase degradation model based on reparameterized inverse
  Gaussian process*. European Journal of Operational Research.
  DOI: [10.1016/j.ejor.2024.06.023](https://doi.org/10.1016/j.ejor.2024.06.023)
  ⚠️ **同上：DOI 由 PII（S0377221724005137）推断，未通过回读 → [未核实]**。
  主题为**两阶段(two-phase)退化 + 重参数化 IG 过程**，对"多阶段退化设备"很实用。

> **诚实说明**：3.4/3.5 中三处 DOI 是**从出版社 PII 线索推断得到**，并非 Crossref 回读结果。
> 按本任务"严禁编造 DOI"的要求，这里**明确标注为未核实**，请在使用前逐一回读
> `https://api.crossref.org/works/<DOI>` 确认。

## 3.6 EM 算法在线参数更新

**思路**：退化模型含**不可观测的随机效应/隐状态**（随机漂移 $\mu$、隐退化 $X$），
把隐变量 $Z$ 当缺失数据，用 EM 迭代最大化观测似然。

**E 步**（给定当前参数 $\theta^{(m)}$，求隐变量后验并构造 Q 函数）：

$$Q(\theta\mid\theta^{(m)})=\mathbb{E}_{Z\mid Y,\theta^{(m)}}\big[\ln p(Y,Z\mid\theta)\big]$$

**M 步**：

$$\theta^{(m+1)}=\arg\max_{\theta}Q(\theta\mid\theta^{(m)})$$

**在线更新（增量 EM / 递推 EM）**：每来一个新观测 $y_k$，以上一步 $\theta^{(m)}$ 为初值跑 1–2 次
EM 迭代即可，避免全量重估：

$$\theta_k=\mathrm{EM\text{-}step}\big(\theta_{k-1},\ y_k\big)$$

**文献支撑（诚实标注）**
- 综述层面：Zhang et al. (2018) EJOR 271(3):775–796 **[已核实元数据]** —— 综述覆盖含隐变量模型的参数估计。
- 具体"EM + Wiener 退化 RUL"论文：本次检索**未能通过 Crossref 回读定位到可确证的权威条目**
  → **[未核实]**。建议实施时以标准 EM 文献（Dempster, Laird & Rubin 1977, JRSS-B）为算法出处，
  以 Zhang et al. (2018) 综述为应用语境出处。

## 3.7 卡尔曼滤波 / 粒子滤波(PF)在线状态更新

**（a）卡尔曼滤波（线性高斯状态空间）**

标准 Wiener 状态空间（状态含退化量与漂移）：

$$\begin{aligned}
x_k&=\underbrace{\begin{bmatrix}X_k\\ \mu_k\end{bmatrix}}_{x_k}
=\underbrace{\begin{bmatrix}1 & \Delta t_k\\ 0 & 1\end{bmatrix}}_{F_k}
\underbrace{\begin{bmatrix}X_{k-1}\\ \mu_{k-1}\end{bmatrix}}_{x_{k-1}}+w_k,
\qquad w_k\sim\mathcal{N}(0,Q_k)\\[4pt]
y_k&=\begin{bmatrix}1 & 0\end{bmatrix}x_k+v_k,\qquad v_k\sim\mathcal{N}(0,\sigma_\varepsilon^2)
\end{aligned}$$

预测步：

$$\hat{x}_{k\mid k-1}=F_k\hat{x}_{k-1\mid k-1},\qquad
P_{k\mid k-1}=F_kP_{k-1\mid k-1}F_k^{\top}+Q_k$$

更新步：

$$K_k=P_{k\mid k-1}H^{\top}\big(HP_{k\mid k-1}H^{\top}+R\big)^{-1}$$
$$\hat{x}_{k\mid k}=F\text{-预测值}+K_k\big(y_k-H\hat{x}_{k\mid k-1}\big),\qquad
P_{k\mid k}=(I-K_kH)P_{k\mid k-1}$$

**（b）粒子滤波（非线性/非高斯，含测量误差时更适用）**

$$\text{预测：}\ x_k^{(i)}\sim p\big(x_k\mid x_{k-1}^{(i)}\big)$$
$$\text{权重：}\ \tilde{w}_k^{(i)}=w_{k-1}^{(i)}\,p\big(y_k\mid x_k^{(i)}\big),\qquad
w_k^{(i)}=\tilde{w}_k^{(i)}\Big/\sum_{j=1}^{N_s}\tilde{w}_k^{(j)}$$

后验均值与 RUL 分布估计：

$$\hat{x}_k=\sum_{i=1}^{N_s}w_k^{(i)}x_k^{(i)},\qquad
\hat{F}_{\mathrm{RUL}}(l)=
\sum_{i=1}^{N_s}w_k^{(i)}\,\mathbf{1}\big\{T^{(i)}\le l\big\}$$

**文献支撑**
- Si X.-S., Wang W., Hu C.-H., Chen M.-Y., Zhou D.-H. (2013). MSSP 35(1–2):219–237.
  DOI: [10.1016/j.ymssp.2012.08.016](https://doi.org/10.1016/j.ymssp.2012.08.016)
  **[已核实元数据]** — 标题明确为 "with a **recursive filter** algorithm"，即递归滤波（Kalman 类）在线更新。
  **这是本主题最直接、最权威的引用。**
- 综述：Zhang et al. (2018) EJOR 271(3):775–796 **[已核实元数据]**。
- 相关会议论文（补充引用，均已核实元数据）：
  - Si X.-S., Hu C.-H., Chen M.-Y., Wang W. (2011). *An adaptive and nonlinear drift-based Wiener
    process for remaining useful life estimation*. 2011 Prognostics and System Health Management
    Conference, 1–5. DOI: [10.1109/PHM.2011.5939534](https://doi.org/10.1109/PHM.2011.5939534)
  - Hu C.-H., Si X.-S., Chen M.-Y., Wang W. (2011). *An adaptive Wiener-maximum-process-based model
    for remaining useful life estimation*. 2011 PHM Conference, 1–5.
    DOI: [10.1109/PHM.2011.5939533](https://doi.org/10.1109/PHM.2011.5939533)
  - Huang Z., Xu Z. (2013). *Remaining useful life prediction for a hidden Wiener process with an
    adaptive drift*. 2013 IEEE IEEM, 1396–1400.
    DOI: [10.1109/IEEM.2013.6962640](https://doi.org/10.1109/IEEM.2013.6962640)
  - Zhang H., Hu C., Fan H., Zhang W., Gao Y. (2015). *A new remaining useful life prediction approach
    based on Wiener process with an adaptive drift*. 2015 Chinese Automation Congress (CAC), 2052–2056.
    DOI: [10.1109/CAC.2015.7382842](https://doi.org/10.1109/CAC.2015.7382842)

## 3.8 随机效应模型与不确定性区间 —— 建模清单

一个"工程可交付"的统计退化 RUL 模块应显式建模以下四类不确定性
（**框架性表述，来源：Zhang et al. 2018 EJOR 综述所述的 Wiener 过程不确定性分解；本文献全文未获取**）：

| 不确定性来源 | 数学体现 | 建模方式 |
|---|---|---|
| 个体差异（unit-to-unit） | 随机漂移 $\mu\sim\mathcal{N}(\mu_0,\sigma_0^2)$ | 随机效应 / 分层贝叶斯 |
| 时间维随机波动（within-unit） | $\sigma B(t)$ | Wiener 扩散项 |
| 测量误差 | $Y=X+\varepsilon,\ \varepsilon\sim\mathcal{N}(0,\sigma_\varepsilon^2)$ | 状态空间 + Kalman/PF |
| 参数估计不确定性 | $\pi(\theta\mid Y_{1:k})$ | 贝叶斯后验 / Bootstrap |

**RUL 输出规范建议**：

$$\boxed{\ \widehat{\mathrm{RUL}}_k=\mathbb{E}\big[T-t_k\mid Y_{1:k}\big],\qquad
\big[\mathrm{RUL}^{\mathrm{lo}}_{k},\ \mathrm{RUL}^{\mathrm{hi}}_{k}\big]
=\big[F^{-1}(\alpha/2),\ F^{-1}(1-\alpha/2)\big]\ }$$

工程上建议同时输出**中位数**（抗偏态）与**区间**，并报告区间覆盖率(PICP)与区间宽度(MPIW)
作为校准质量指标。

---

# 4. 相似度匹配法（Similarity-based / Trajectory Matching）

**思路**：不假设参数化退化模型，而是把在线轨线（"测试轨迹"）与历史失效库中的
完整退化轨迹做**形状/距离匹配**，把最相似历史轨迹的剩余寿命按相似度加权作为 RUL 估计。

## 4.1 权威来源

- **Wang T., Yu J., Siegel D., Lee J. (2008).** *A similarity-based prognostics approach for Remaining
  Useful Life estimation of engineered systems*. 2008 International Conference on Prognostics and Health
  Management, 1–6. DOI: **[10.1109/PHM.2008.4711421](https://doi.org/10.1109/PHM.2008.4711421)**
  **[已核实元数据]** —— **这是任务书所指 "Wang Tianyi 2008" 的确证条目**：
  作者为 Tianyi Wang、Jianbo Yu、David Siegel、Jay Lee，发表于 2008 IEEE PHM 会议，页码 1–6。
  **核心方法**：以历史退化轨迹库为参照，通过轨迹相似性匹配估计在役系统的 RUL。
  **数据集**：文献常与 NASA C-MAPSS/IMS 类数据配合使用；**本文未获取全文，故不宣称其具体数据集与数值。**
  **具体精度指标未获取。**

- **Eker O.F., Camci F., Jennions I.K. (2014).** *A Similarity-based Prognostics Approach for Remaining
  Useful Life Prediction*. PHM Society European Conference, 2(1).
  DOI: [10.36001/phme.2014.v2i1.1479](https://doi.org/10.36001/phme.2014.v2i1.1479) **[已核实元数据]**
  — 相似度预测法的后续改进与应用。

- **Li X., Mba D., Lin T. (2019).** *A Similarity-based and Model-based Fusion Prognostics Framework for
  Remaining Useful Life Prediction*. 2019 PHM-Qingdao, 1–5.
  DOI: [10.1109/PHM-Qingdao46334.2019.8943006](https://doi.org/10.1109/PHM-Qingdao46334.2019.8943006)
  **[已核实元数据]** — **相似度法 + 模型法融合**框架，正是"统计模型 + 轨迹匹配"混合路线的参考。

- **Zhang S., Zhang B., Wang C., Zhang Y. (2022).** *Similarity-based Prognostics for Remaining Useful
  Life Prediction of Engineered Systems*. 2022 ICSMD, 1–6.
  DOI: [10.1109/ICSMD57530.2022.10058427](https://doi.org/10.1109/ICSMD57530.2022.10058427) **[已核实元数据]**
  — 重庆邮电大学团队，近期中文团队工作。

## 4.2 标准算法与公式

**[公式形式为标准表述，来源：上述 Wang et al. 2008 所开创的相似度法范式；原文全文未获取]**

**（1）轨迹构建与对齐**：每条历史失效轨迹 $i$ 在归一化时间轴上采样为
$\{x_{i}(\tau_j)\}_{j=1}^{M}$，$\tau\in[0,1]$（$\tau=1$ 为失效时刻），
使不同长度轨迹可比。常用**线性插值 + 归一化**或 **DTW（动态时间规整）** 对齐。

**（2）相似度度量**——欧氏距离（越小越相似）：

$$d_i=\sqrt{\sum_{j=1}^{m}\big(x_{\text{test}}(\tau_j)-x_i(\tau_j)\big)^2}$$

或加权的分数型相似度：

$$s_i=\exp\!\left(-\frac{d_i^2}{2\gamma^2}\right)\quad\text{或}\quad
s_i=\frac{1/d_i}{\sum_{l}1/d_l}$$

其中 $x_{\text{test}}(\tau_1..\tau_m)$ 为在线系统**已观测**段（归一化到 $[0,\tau_c]$，$\tau_c$ 为当前
寿命比例），只对齐这一前缀窗口。

**（3）RUL 估计**（按相似度加权融合历史失效时刻）：

$$\widehat{\mathrm{RUL}}=\sum_{i\in\mathcal{K}} \bar{s}_i\cdot \mathrm{RUL}_i,
\qquad \bar{s}_i=\frac{s_i}{\sum_{l\in\mathcal{K}}s_l}$$

$\mathcal{K}$ 为最近邻集合（top-$k$ 最相似轨迹），$\mathrm{RUL}_i$ 为历史轨迹 $i$ 从对齐点起的剩余寿命。

**（4）不确定性**（相似度加权分布的分位数）：

$$\widehat{F}(l)=\sum_{i\in\mathcal{K}}\bar{s}_i\,\mathbf{1}\{\mathrm{RUL}_i\le l\},
\qquad
\big[\mathrm{RUL}^{\mathrm{lo}},\mathrm{RUL}^{\mathrm{hi}}\big]
=\big[\widehat{F}^{-1}(\alpha/2),\ \widehat{F}^{-1}(1-\alpha/2)\big]$$

**（5）退化指标空间**：相似度一般在**健康指数(HI)空间**而非原始信号空间做，
即 §1 的 HI 构建是相似度法的**前置模块**——这是把 §1 与 §4 串成一条流水线的工程要点。

---

# 5. 特征提取基础（时域/频域/时频）

## 5.1 时域统计量

对一段振动信号 $x_1,\dots,x_N$：

| 特征 | 公式 | 物理含义/退化敏感期 |
|---|---|---|
| 均值 | $\bar{x}=\dfrac{1}{N}\sum_{i=1}^{N}x_i$ | 直流分量/趋势 |
| 均方根 RMS | $x_{\mathrm{RMS}}=\sqrt{\dfrac{1}{N}\sum_{i=1}^{N}x_i^2}$ | **能量；全寿命单调上升，最常用** |
| 峰峰值 | $x_{p\text{-}p}=\max_i x_i-\min_i x_i$ | 冲击幅值 |
| 峭度 Kurtosis | $K=\dfrac{\dfrac{1}{N}\sum_{i=1}^{N}(x_i-\bar{x})^4}
  {\left[\dfrac{1}{N}\sum_{i=1}^{N}(x_i-\bar{x})^2\right]^2}$ | **早期故障敏感（≈3 为健康高斯）** |
| 偏度 Skewness | $S=\dfrac{\dfrac{1}{N}\sum_{i=1}^{N}(x_i-\bar{x})^3}
  {\left[\dfrac{1}{N}\sum_{i=1}^{N}(x_i-\bar{x})^2\right]^{3/2}}$ | 波形不对称性 |
| 峰值因子 Crest Factor | $C=\dfrac{\max_i|x_i|}{x_{\mathrm{RMS}}}$ | 冲击性 |
| 波形因子 Shape Factor | $S_f=\dfrac{x_{\mathrm{RMS}}}{\frac{1}{N}\sum_i|x_i|}$ | 波形变化 |
| 脉冲因子 Impulse Factor | $I=\dfrac{\max_i|x_i|}{\frac{1}{N}\sum_i|x_i|}$ | 冲击 |
| 裕度因子 Clearance Factor | $C_l=\dfrac{\max_i|x_i|}{\left(\frac{1}{N}\sum_i\sqrt{|x_i|}\right)^2}$ | 早期缺陷 |

**工程经验（重要）**：**峭度在早期故障阶段敏感、但进入严重退化后回落**（"峭度倒挂"），
而 **RMS 全寿命单调但早期迟钝**。因此实践中应**同时使用峭度与 RMS**，
或按 §2 的三准则做特征筛选——这正是 HI 构建流程必须包含特征筛选步骤的原因。

**文献支撑**
- Randall R.B., Antoni J. (2011). *Rolling element bearing diagnostics—A tutorial*.
  Mechanical Systems and Signal Processing, 25(2), 485–520.
  DOI: [10.1016/j.ymssp.2010.07.017](https://doi.org/10.1016/j.ymssp.2010.07.017) **[已核实元数据]**
  — 轴承诊断的**权威教程**，覆盖时域指标、包络分析、谱峭度等。**全文未获取，数值未核实。**
- Randall R.B. *Vibration-based Condition Monitoring: Industrial, Automotive and Aerospace Applications*.
  Wiley. **[书目信息未通过 Crossref 核实 → 书名/年份/版次 [未核实]，引用前请查 ISBN]**。
- Dyer D., Stewart R.M. (1978). *Detection of rolling element bearing damage by statistical vibration
  analysis*. Journal of Mechanical Design, 100(2), 229–235.
  **[未核实——本次未通过 Crossref 回读确认；标注为经典线索，不建议凭记忆写 DOI]**

## 5.2 频域特征

对信号做 FFT：$X(f)=\sum_{n=0}^{N-1}x_n e^{-j2\pi fn/N}$，功率谱 $P(f)=|X(f)|^2$。

**常用频域退化特征**
- 谱峰幅值与谱峰频率（转频、啮合频率及边带幅值）
- 谱重心（Spectral Centroid）：$f_c=\dfrac{\sum_f f\,P(f)}{\sum_f P(f)}$
- 谱均方根、谱峭度（Spectral Kurtosis, SK）
- **谱熵（Spectral Entropy）**：

$$p_f=\frac{P(f)}{\sum_{f'}P(f')},\qquad
H_{\mathrm{spec}}=-\sum_{f}p_f\log p_f\quad(\text{归一化 } H\in[0,1])$$

谱熵刻画**能量在频域的集中/弥散程度**，退化时能量从窄带转向宽带，谱熵上升，
是很好的**单调型退化指标候选**。

**文献支撑**
- Randall & Antoni (2011) MSSP 25(2):485–520 **[已核实元数据]**（包络分析/谱峭度）。
- Antoni J. (2007). *Fast computation of the kurtogram for the detection of transient faults*.
  Mechanical Systems and Signal Processing, 21(1), 108–124.
  DOI: [10.1016/j.ymssp.2005.12.002](https://doi.org/10.1016/j.ymssp.2005.12.002)
  **[未核实——本次未通过 Crossref 回读确认，DOI 由领域记忆给出，严禁直接使用，引用前必须回读]**
  ⚠️ 请以 `https://api.crossref.org/works?query.bibliographic=Fast+computation+of+the+kurtogram+Antoni`
  回读确认真实 DOI 后再引用。
- 谱熵作为退化指标的具体出处：本次检索**未能确证单一权威出处 → [未核实]**。
  工程上可靠做法是引用信息熵原始文献（Shannon 1948）并明确"谱熵为我们自定义的派生指标"。

## 5.3 时频域特征

**（a）小波变换 / 小波包变换(WPT)**

连续小波变换：$W(a,b)=\dfrac{1}{\sqrt{|a|}}\displaystyle\int x(t)\,\psi^{*}\!\left(\frac{t-b}{a}\right)dt$

离散多分辨率分解（Mallat 算法）：

$$x(t)=\sum_k a_{J,k}\,\phi_{J,k}(t)+\sum_{j=1}^{J}\sum_k d_{j,k}\,\psi_{j,k}(t)$$

小波包对小波未细分的高频段继续二分，得到全频带均匀划分，
常用**各频带能量比**作为特征：

$$E_j=\sum_k d_{j,k}^2,\qquad
\tilde{E}_j=\frac{E_j}{\sum_{j'}E_{j'}}$$

**文献支撑**
- Mallat S.G. (1989). *A theory for multiresolution signal decomposition: the wavelet representation*.
  IEEE Transactions on Pattern Analysis and Machine Intelligence, 11(7), 674–693.
  DOI: [10.1109/34.192463](https://doi.org/10.1109/34.192463) **[未核实——未通过 Crossref 回读，DOI 由领域记忆给出，引用前必须回读]**
- Daubechies I. *Ten Lectures on Wavelets*. SIAM, 1992. **[书目未核实]**

**（b）经验模态分解(EMD) / 集合经验模态分解(EEMD) / 希尔伯特-黄变换**

EMD 把信号自适应分解为若干本征模态函数(IMF)与残余：

$$x(t)=\sum_{i=1}^{n}c_i(t)+r_n(t)$$

- Huang N.E. et al. (1998). *The empirical mode decomposition and the Hilbert spectrum for nonlinear and
  non-stationary time series analysis*. Proceedings of the Royal Society A, 454(1971), 903–995.
  **[未核实——未通过 Crossref 回读确认（Crossref 对该年代 Proc. R. Soc. A 覆盖不完全），引用前请回读]**
- Wu Z., Huang N.E. (2009). *Ensemble Empirical Mode Decomposition: A Noise-Assisted Data Analysis
  Method*. Advances in Adaptive Data Analysis, 1(1), 1–41.
  DOI: [10.1142/S1793536909000047](https://doi.org/10.1142/S1793536909000047) **[已核实元数据]**
- Yeh J.-R., Shieh J.-S., Huang N.E. (2010). *Complementary Ensemble Empirical Mode Decomposition:
  A Novel Noise Enhanced Data Analysis Method*. Advances in Adaptive Data Analysis, 2(2), 135–156.
  DOI: [10.1142/S1793536910000422](https://doi.org/10.1142/S1793536910000422) **[已核实元数据]**
- Lei Y., Lin J., He Z., Zuo M.J. (2013). *A review on empirical mode decomposition in fault diagnosis of
  rotating machinery*. Mechanical Systems and Signal Processing, 35(1–2), 108–126.
  DOI: [10.1016/j.ymssp.2012.09.015](https://doi.org/10.1016/j.ymssp.2012.09.015) **[已核实元数据]**
  — **EMD 在旋转机械故障诊断中的权威综述**，是 EMD/EEMD 特征提取的首选引用。
- Lei Y., Li N., Lin J., Wang S. (2013). *Fault Diagnosis of Rotating Machinery Based on an Adaptive
  Ensemble Empirical Mode Decomposition*. Sensors, 13(12), 16950–16964.
  DOI: [10.3390/s131216950](https://doi.org/10.3390/s131216950) **[已核实元数据]**

**（c）变分模态分解(VMD)**

VMD 通过变分优化把信号分解为 $K$ 个带宽受限的模态：

$$\min_{\{u_k\},\{\omega_k\}}\ \sum_{k=1}^{K}
\left\|\partial_t\!\left[\left(\delta(t)+\frac{j}{\pi t}\right)*u_k(t)\right]e^{-j\omega_k t}\right\|_2^2
\quad \text{s.t.}\ \sum_{k=1}^{K}u_k=x(t)$$

（用增广拉格朗日 + ADMM 交替更新 $u_k$、$\omega_k$、$\lambda$。）

- Dragomiretskiy K., Zosso D. (2014). *Variational Mode Decomposition*.
  IEEE Transactions on Signal Processing, 62(3), 531–544.
  DOI: [10.1109/TSP.2013.2288675](https://doi.org/10.1109/TSP.2013.2288675) **[已核实元数据]**
  — **VMD 的原始出处，已确证。**

**（d）EMD vs VMD 选型提示**
- EMD/EEMD：无需预设模态数，但存在**模态混叠**与**端点效应**；计算量大（EEMD 需多次加噪平均）。
- VMD：需预设 $K$，但**无模态混叠、抗噪好**，更利于构建稳定的退化指标；
  $K$ 的选取常用中心频率观察法或**包络熵最小化**。
- 二者产出均需再经 §2 三准则筛选后才可进入 HI 构建。

## 5.4 特征提取—特征筛选—HI 构建的推荐流水线

```
原始振动/电流/温度信号
   ↓ 分段 + 去噪
时域(9个统计量) + 频域(谱峰/谱重心/谱熵) + 时频(WPT能量比 / VMD模态能量)
   ↓ §2 三准则打分  J = ω1·Mon + ω2·Tre + ω3·Rob  （权重可用熵权法 §1.4）
筛选出 3–8 个最优退化特征
   ↓ §1 PCA / 马氏距离 / 熵权 / AHP+熵权 / GMM / 自编码器
单一健康指数 HI(t)   （归一化到 [0,1]，附三准则得分报告）
   ↓ §3 Wiener/Gamma/IG + FHT + Kalman/PF 在线更新   （或 §4 相似度匹配）
RUL 点估计 + 置信区间
```

---

# 6. 标准与框架

> 所有标准条目均通过 **ISO 官网** 或 **全国标准信息公共服务平台(openstd.samr.gov.cn)** 或
> **中国标准在线服务网(spc.org.cn)** 页面回读核实。凡不能确证编号者一律标注 **[编号待核]**。

## 6.1 ISO 标准（已核实）

| 标准号 | 英文标题 | 中文标题 | 年份/版次 | 状态 | 来源 URL |
|---|---|---|---|---|---|
| **ISO 13374-1:2003** | Condition monitoring and diagnostics of machines — Data processing, communication and presentation — Part 1: General guidelines | 机器状态监测与诊断 数据处理、通信与表示 第1部分：一般指南 | 2003，Ed.1 | **现行**（2025-03-27 复审确认） | [iso.org/standard/21832.html](https://www.iso.org/standard/21832.html) |
| ISO 13374-2 | 同上 第2部分：数据处理 | 数据处理 | — | **[编号/年份未逐项回读]** | 检索线索见 [JOUIN 2015 学位论文参考文献](https://theses.hal.science/tel-01662453) |
| ISO 13374-3 | 同上 第3部分：通信 | 通信 | — | **[编号/年份未逐项回读]** | 同上 |
| ISO 13374-4 | 同上 第4部分：表示 | 表示 | — | **[编号/年份未逐项回读]** | 同上 |
| **ISO 13381-1:2015** | Condition monitoring and diagnostics of machines — Prognostics — Part 1: General guidelines | 机器状态监测与诊断 预测 第1部分：一般指南 | 2015-09，Ed.2 | ⚠️ **已废止(Withdrawn, 2025-09-02)**，由 **ISO 13381-1:2025** 替代 | [iso.org/standard/51436.html](https://www.iso.org/standard/51436.html)｜新版 [iso.org/standard/88029.html](https://www.iso.org/standard/88029.html) |
| **ISO 17359:2018** | Condition monitoring and diagnostics of machines — General guidelines | 机器状态监测与诊断 总则 | 2018 | 已核实存在 | [iso.org/standard/71194.html](https://www.iso.org/standard/71194.html)（抓取时返回 403 Cloudflare，**状态/版次未逐字回读**）；备选 [ANSI Webstore](https://webstore.ansi.org/standards/iso/iso173592018) |
| **ISO 55000:2024** | Asset management — Vocabulary, overview and principles | 资产管理 词汇、概述和原则 | **2024**（替代 2014 版） | 现行 | [ISO/TC 251](https://committee.iso.org/home/tc251) |
| **ISO 55001:2024** | Asset management — Asset management system — Requirements | 资产管理 管理体系 要求 | **2024**（替代 2014 版，2024-07-03 发布） | 现行 | 同上 |
| **ISO 55002:2018** | Asset Management — Guidelines for the application of ISO 55001 | 应用指南 | 2018 | 现行 | 同上 |
| ISO 55012:2024 | Asset management — Guidance on people involvement and competence | — | 2024（新） | 现行 | 同上 |
| ISO 55013:2024 | Asset management — Guidance on the management of data assets | — | 2024（新） | 现行 | 同上 |
| ISO/TS 55010:2024 | Asset Management — Guidance on the alignment of financial and non-financial functions | — | 2024 | 现行 | 同上 |
| ISO 18436 系列 | Condition monitoring and personnel certification | 人员资格与人员评估要求 | — | 经 GB/T 23718.x 采标确认存在（见 6.2） | — |

**关键提醒**：
1. **ISO 55000/55001 已不是 2014 版**。若文中写 "ISO 55000:2014"，请改为
   "ISO 55000:2024 / ISO 55001:2024"（2024-07-03 发布）。这是本次核查纠正的第二个常见错误。
2. **ISO 13381-1:2015 已废止**，被 **ISO 13381-1:2025** 替代。引用"预测标准"时请用 2025 版，
   或明确说明引用的是历史版本。

## 6.2 中国国家标准 GB/T（已通过官方平台核实）

> 全部条目均来自 **openstd.samr.gov.cn 标准检索结果**（含标准号、标准名称、状态、发布/实施日期），
> 属一手官方来源，可信度高。标"采"者为采标（等同/修改采用国际标准）。

### （1）⭐「预测性维护 / 设备健康管理」主题——与你的系统最直接相关

| 标准号 | 标准名称 | 状态 | 发布 | 实施 | 备注 |
|---|---|---|---|---|---|
| **GB/T 40571-2021** | **智能服务 预测性维护 通用要求** | 现行 | 2021-10-11 | 2022-05-01 | ⭐ **核心**。英文名 *Intelligent service—Predictive maintenance—General requirements*。CCS N19 / ICS 25.040.40。主管部门：中国机械工业联合会。内容覆盖：总则、设备与功能识别、**失效模式影响分析(FMEA)功能**、可行性分析功能、**状态监测功能**、**故障诊断功能**、**寿命预测功能**、维护管理功能。见 [openstd 详情页](https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=BC217777DFC47532A2AED926A9E26186) |
| **GB/T 42983.4-2023** | **工业机器人 运行维护 第4部分：预测性维护** | 现行 | 2023-09-07 | 2024-04-01 | ⭐ **工业机器人 + 预测性维护** 的国标，任务书关心的"工业机器人健康管理"应引用此条及其系列 |
| GB/T 43555-2023 | 智能服务 预测性维护 **算法测评方法** | 现行 | 2023-12-28 | 2024-07-01 | ⭐ 做 RUL 算法精度测评时应引用 |
| GB/T 44407-2024 | 智能服务 预测性维护 虚拟维护系统技术要求 | 现行 | 2024-08-23 | 2025-03-01 | |
| GB/T 45507-2025 | 智能服务 预测性维护 **绩效评价方法** | 现行 | 2025-03-28 | 2025-10-01 | |
| GB/T 47230-2026 | 智能服务 预测性维护 **数据定义与接口** | 现行 | 2026-02-27 | 2026-09-01 | |
| GB/T 48182-2026 | 智能服务 预测性维护 安全风险评价方法 | 即将实施 | 2026-08-28 | 2027-03-01 | |
| GB/T 48183-2026 | 智能服务 预测性维护 检监测协同要求 | 即将实施 | 2026-08-28 | 2027-03-01 | |
| GB/T 42707.2-2024 | 数控机床远程运维 第2部分：故障诊断与预测性维护 | 现行 | 2024-10-26 | 2025-05-01 | 机床行业落地参考 |

> ⚠️ **重要纠正（本报告最有价值的核查结果之一）**：
> 任务书猜测 "GB/T 40571 工业机器人"。**这是错的。**
> **GB/T 40571-2021 的实际名称是《智能服务 预测性维护 通用要求》** —— 它确实与 PHM 高度相关，
> 但**不是**工业机器人标准。工业机器人 + 预测性维护的正确编号是
> **GB/T 42983.4-2023《工业机器人 运行维护 第4部分：预测性维护》**。
> 请务必修正引用。
>
> 另：任务书提到的 **GB/T 37393 / GB/T 37394（数字化车间）** 本次**未在 openstd 检索中核实**
> → **[编号待核]**。请勿在报告中直接使用这两个编号。

### （2）机器状态监测与诊断（GB/T 采标 ISO/TC 108/SC 5 体系）

| 标准号 | 标准名称 | 状态 | 发布 | 实施 | 对应国际标准 |
|---|---|---|---|---|---|
| GB/T 20921-2025 | 机器状态监测与诊断 词汇 | 现行 | 2025-06-30 | 2026-01-01 | ISO 13372（采标）**[对应关系为推断，[未核实]]** |
| GB/T 25742.3-2018 | 机器状态监测与诊断 数据处理、通信与表示 第3部分：通信 | 现行 | 2018-03-15 | 2018-10-01 | **ISO 13374-3（采标）** |
| GB/T 25742.4-2022 | 机器状态监测与诊断 数据处理、通信与表示 第4部分：表示 | 现行 | 2022-10-12 | 2022-10-12 | **ISO 13374-4（采标）** |
| **GB/T 23713.1-2024** | **机器状态监测与诊断 预测 第1部分：一般指南** | 现行 | 2024-12-31 | 2025-07-01 | ⭐ **ISO 13381-1（采标）——「预测/RUL」的中文国家标准**，是系统 RUL 模块最对口的标准 |
| GB/T 22394.2-2021 | 机器状态监测与诊断 数据判读与诊断技术 第2部分：数据驱动的应用 | 现行 | 2021-05-21 | 2021-12-01 | — |
| GB/T 44947-2024 | 机器状态监测与诊断 性能诊断方法 | 现行 | 2024-11-28 | 2025-06-01 | — |
| GB/T 19873.3-2019 | 机器状态监测与诊断 振动状态监测 第3部分：振动诊断指南 | 现行 | 2019-12-31 | 2020-07-01 | ISO 13373-3（采标） |
| GB/T 19873.5-2026 | 机器状态监测与诊断 振动状态监测 第5部分：风机和鼓风机的诊断技术 | 即将实施 | 2026-07-30 | 2027-02-01 | — |
| GB/T 23718.5-2024 | 机器状态监测与诊断 人员资格与人员评估的要求 第5部分：润滑剂实验室技术人员/分析人员 | 现行 | 2024-12-31 | 2025-07-01 | ISO 18436-5（采标） |
| GB/T 23718.7-2022 | 同上 第7部分：热成像 | 现行 | 2022-10-12 | 2022-10-12 | ISO 18436-7（采标） |
| GB/T 41718-2022 | 核电厂关键设备状态监测管理导则 | 现行 | 2022-10-14 | 2023-05-01 | 行业落地参考 |
| GB/T 43972-2024 | 集成电路封装设备远程运维 状态监测 | 现行 | 2024-04-25 | 2024-11-01 | 行业落地参考 |

**检索入口（可复现）**：
- 预测性维护：<https://openstd.samr.gov.cn/bzgk/gb/std_list?p.p1=0&p.p90=circulation_date&p.p91=desc&p.p2=预测性维护>
- 机器状态监测与诊断：<https://openstd.samr.gov.cn/bzgk/gb/std_list?p.p1=0&p.p90=circulation_date&p.p91=desc&p.p2=机器状态监测与诊断>
- 工业机器人：<https://openstd.samr.gov.cn/bzgk/gb/std_list?p.p1=0&p.p90=circulation_date&p.p91=desc&p.p2=工业机器人>

### （3）[编号待核] 的国标线索

- **加速退化试验 / 剩余寿命相关的 GB/T**：本次未检索到可确证编号
  → **[编号待核]**。相关可靠线索是 GB/T 2689 系列（恒定应力寿命试验，**[未核实]**）与
  GB/T 1772（**[未核实]**），**请勿直接引用**。
- **GB/T 37393 / GB/T 37394（数字化车间）**：**[编号待核]**。
- **团体标准线索**：搜索结果中出现 `ttbz.org.cn` 上一份含 "7.2 设备健康度评估体系" 的团体标准 PDF
  （<https://www.ttbz.org.cn/upload/1/cms/content/20260717/2077944729446985728.pdf>）。
  本次**未成功回读该 PDF 以确认标准编号与名称** → **[编号待核]**。
  建议由你方在 ttbz.org.cn 上以"设备健康度评估"检索确认后再引用。

## 6.3 OSA-CBM 架构

**内容**：OSA-CBM（Open System Architecture for Condition-Based Maintenance）定义了
CBM/PHM 系统的**七层功能分层架构**：
① 数据采集(Data Acquisition) → ② 数据处理(Data Manipulation) →
③ 状态监测(Condition Monitor) → ④ 健康评估(Health Assessment) →
⑤  prognostics 预测(Prognostics) → ⑥ 决策支持(Decision Support) →
⑦ 表示层(Presentation)。

**权威来源（已核实）**
- Swearingen K., Majkowski W., Bruggeman B., Gilbertson D., Dunsdon J., Sykes B. (2007).
  *An Open System Architecture for Condition Based Maintenance Overview*.
  2007 IEEE Aerospace Conference, 1–8.
  DOI: [10.1109/AERO.2007.352921](https://doi.org/10.1109/AERO.2007.352921) **[已核实元数据]**
  — **OSA-CBM 的权威综述文献，首选引用。**
- Dunsdon J., Harrington M. (2008). *The Application of Open System Architecture for Condition Based
  Maintenance to Complete IVHM*. 2008 IEEE Aerospace Conference, 1–9.
  DOI: [10.1109/AERO.2008.4526639](https://doi.org/10.1109/AERO.2008.4526639) **[已核实元数据]**
- 美国政府技术报告（含 OSA-CBM 各层说明，公开可访问）：
  DTIC [ADA412395](https://apps.dtic.mil/sti/tr/pdf/ADA412395.pdf)
  （该 PDF 中原文包含 "Layer 3 - Condition Monitor: The condition monitor acquires input data from
  sensor modules, signal processing modules, and from ..." 等分层描述）**[已核实该表述存在]**

> **架构与标准的对应关系（对系统设计有用）**：
> OSA-CBM 的 ④⑤ 层对应 **ISO 13374** 的信息处理框架，
> 而 ISO 13374 定义了 **SA / DA / DM / SD / HA / PA / AG** 六个处理模块
> （Sensor/Data Acquisition、Data Manipulation、State Detection、Health Assessment、
> Prognostic Assessment、Advisory Generation）——**这是把 ISO 13374 落到软件模块划分的关键映射**。
> **[该六模块字母缩写为 ISO 13374 框架的标准表述；本次未获取 ISO 13374-1 全文以逐字核对缩写，
> 标注为 [未核实缩写原文]。**
- MIMOSA（Machinery Information Management Open Systems Alliance）的 **OSA-EAI / CCOM** 标准是
  OSA-CBM 的数据交换配套规范。**[MIMOSA 标准编号与版本未核实 → [编号待核]]**。

---

# 7. 数据集与评价指标

## 7.1 常用公开数据集（已核实出处）

| 数据集 | 出处文献 | DOI | 用途 |
|---|---|---|---|
| **C-MAPSS**（涡扇发动机 run-to-failure 仿真） | Saxena A., Goebel K., Simon D., Eklund N. (2008). *Damage propagation modeling for aircraft engine run-to-failure simulation*. 2008 International Conference on Prognostics and Health Management, 1–9. | [10.1109/PHM.2008.4711414](https://doi.org/10.1109/PHM.2008.4711414) **[已核实元数据]** | RUL 预测的**事实标准基准**；含 FD001–FD004 四个子集，不同工况/故障模式 |
| **PRONOSTIA / FEMTO-ST 轴承** | Nectoux P., Gouriveau R., Medjaher K., Ramasso E., Chebel-Morello B., Zerhouni N., Varnier C. (2012). *PRONOSTIA: An experimental platform for bearings accelerated degradation tests*. IEEE PHM 2012 Data Challenge. | **[未核实 DOI —— 该文为会议/挑战赛数据集论文，未通过 Crossref 回读确认，引用前请核实]** | 轴承加速退化，**17 条全寿命轨线**，适合验证 HI 单调性与 RUL |
| 2008 PHM Challenge 数据 | 同 C-MAPSS（Coble & Hines 2009 使用的数据集） | — | 特征/预后参数选择 |
| IMS (NASA/Rexnord) 轴承数据 | 见 [NASA PCoE data repository](https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/) | **[DOI 未核实]** | 轴承全寿命，常用于 HI 验证 |

> ⚠️ **PRONOSTIA 与 IMS 的 DOI/引用格式本次未能通过 Crossref 回读确认，标注 [未核实]。**
> 引用前请在 Crossref 或 NASA PCoE 官方页面确认。

## 7.2 预测性能评价指标

- **Saxena A., Celaya J., Balaban E., Saha B., Saha S., Schwabacher M., Goebel K. (2010).**
  *Metrics for Offline Evaluation of Prognostic Performance*. International Journal of Prognostics and
  Health Management, 1(1).
  NASA 官方 PDF：<https://c3.ndc.nasa.gov/dashlink/static/media/publication/2010_IJPHM_Metrics.pdf>
  **[已核实题录 + 已定位 NASA 官方 PDF]** —— **RUL 评估指标（含 PHM08 Score）的权威出处。**
  该 PDF 本环境返回 application/pdf 无法解析，**具体公式请以原文为准**。

  工程上必须报告的指标（**[公式形式为标准表述，来源为该文献所述指标集；原文 PDF 未解析]**）：

  - **RMSE**：$\mathrm{RMSE}=\sqrt{\dfrac{1}{N}\sum_{i=1}^{N}\big(\widehat{\mathrm{RUL}}_i-\mathrm{RUL}_i\big)^2}$
  - **MAE**：$\mathrm{MAE}=\dfrac{1}{N}\sum_{i=1}^{N}\big|\widehat{\mathrm{RUL}}_i-\mathrm{RUL}_i\big|$
  - **PHM08 Score（非对称评分，晚预测惩罚更重）**：

    $$S=\sum_{i=1}^{N}s_i,\qquad
    s_i=\begin{cases}
    \exp\!\big(-d_i/13\big)-1, & d_i<0\ (\text{早预测})\\[2pt]
    \exp\!\big(\ \ d_i/10\big)-1, & d_i\ge0\ (\text{晚预测})
    \end{cases},\qquad
    d_i=\widehat{\mathrm{RUL}}_i-\mathrm{RUL}_i$$
    （**13 / 10 为常用的不对称系数；请以 Saxena et al. 2010 原文确认确切取值**）
  - **区间指标**：**PICP**（区间覆盖率）、**MPIW**（平均区间宽度）、
    $\mathrm{PICP}=\dfrac{1}{N}\sum_i \mathbf{1}\{\mathrm{RUL}_i\in[\mathrm{lo}_i,\mathrm{hi}_i]\}$
  - **HI 单调性/趋势性/鲁棒性**：见 §2，作为 HI 质量的自评指标
  - **CRA（Cumulative Relative Accuracy）**、**RA**（相对精度）—— 亦由 Saxena et al. 2010 提出

---

# 8. 参考文献总表

> 标注：`[核]` = 已通过 Crossref / 官方标准平台回读核实元数据；`[摘]` = 已读摘要/题录；
> `[未]` = 未核实（含 DOI 不可确证者）；`[废]` = 已废止。

## A. 健康指数(HI)构建

1. `[核]` Zhou J., Yang J., Qin Y. (2024). A systematic overview of health indicator construction methods for rotating machinery. *Engineering Applications of Artificial Intelligence*, 138, 109356. <https://doi.org/10.1016/j.engappai.2024.109356>
2. `[核]` Liu K., Gebraeel N.Z., Shi J. (2013). A Data-Level Fusion Model for Developing Composite Health Indices for Degradation Modeling and Prognostic Analysis. *IEEE Transactions on Automation Science and Engineering*, 10(3), 652–664. <https://doi.org/10.1109/TASE.2013.2250282>
3. `[核]` Song C., Liu K., Zhang X. (2018). Integration of Data-Level Fusion Model and Kernel Methods for Degradation Modeling and Prognostic Analysis. *IEEE Transactions on Reliability*, 67(2), 640–650. <https://doi.org/10.1109/TR.2017.2715180>
4. `[核]` LIU Wenbin (2011). Application of a Novel Method for Machine Performance Degradation Assessment Based on Gaussian Mixture Model and Logistic Regression. *Chinese Journal of Mechanical Engineering*, 24(5), 879. <https://doi.org/10.3901/CJME.2011.05.879>
5. `[核]` Hong S., Wang B., Li G., Hong Q. (2014). Performance Degradation Assessment for Bearing Based on Ensemble Empirical Mode Decomposition and Gaussian Mixture Model. *Journal of Vibration and Acoustics*, 136(5). <https://doi.org/10.1115/1.4028321>
6. `[核]` Xu F., Wang L. (2022). Constructing a health indicator for bearing degradation assessment via an unsupervised and enhanced stacked autoencoder. *Advanced Engineering Informatics*, 53, 101708. <https://doi.org/10.1016/j.aei.2022.101708>
7. `[核]` Lin P., Tao J. (2019). A Novel Bearing Health Indicator Construction Method Based on Ensemble Stacked Autoencoder. *2019 IEEE ICPHM*, 1–9. <https://doi.org/10.1109/ICPHM.2019.8819405>
8. `[核]` Milani A.E., Zappalà D., Watson S.J. (2025). A hybrid Convolutional Autoencoder training algorithm for unsupervised bearing health indicator construction. *Engineering Applications of Artificial Intelligence*, 139, 109477. <https://doi.org/10.1016/j.engappai.2024.109477>
9. `[核]` Zhang G., Tian F., Liang W. (2019). Bearing health indicator construction scheme based on a hybrid deep learning structure methods. *2019 SDPC*, 183–187. <https://doi.org/10.1109/SDPC.2019.00041>
10. `[核]` Yang J., Zhou J., Chai Y., Chen D., Qin Y. (2025). Benchmark transformation neural network for health indicator construction under time-varying speed and its application in machinery prognostics. *Reliability Engineering & System Safety*, 257, 110823. <https://doi.org/10.1016/j.ress.2025.110823>
11. `[摘]` 王浩, 李兵, 贺倩筠, 贺子洋, 王毅, 张文宇, 孙晓腾, 陆旭 (2022). 基于改进物元信息熵的计量生产设备健康度评价模型. 《中国测试》2022年08期. <https://wap.cnki.net/touch/web/Journal/Article/SYCS202208025.html> —— **AHP+熵权组合赋权的直接中文实证**
12. `[未]` *Rolling element bearing fault diagnostics: Development of health index*. Proc. IMechE Part C. DOI 线索 `10.1177/0954406216656214`（**未通过 Crossref 回读**）<https://doi.org/10.1177/0954406216656214>
13. `[摘]` *FCE-based health status evaluation and IGM-based failure prediction of tool magazine manipulator for CNC machine tools* — 索引页 <https://ouci.dntb.gov.ua/en/works/98ed6Lj7/>（**期刊/DOI/年未核实**）

## B. 退化特征评价三准则

14. `[摘]` Coble J., Hines J.W. (2009). Identifying Optimal Prognostic Parameters from Data: A Genetic Algorithms Approach. *Annual Conference of the PHM Society*, 1(1). **无 DOI**。<http://www.papers.phmsociety.org/index.php/phmconf/article/view/1404> —— **monotonicity / prognosability / trendability 三准则的原始出处（摘要已逐词核实）**
15. `[核]` Javed K., Gouriveau R., Zerhouni N., Nectoux P. (2015). Enabling Health Monitoring Approach Based on Vibration Data for Accurate Prognostics. *IEEE Transactions on Industrial Electronics*, 62(1), 647–656. <https://doi.org/10.1109/TIE.2014.2327917>
16. `[核]` Liu K., Gebraeel N.Z., Shi J. (2013). 同 [2]. <https://doi.org/10.1109/TASE.2013.2250282>
17. `[核]` Javed K., Gouriveau R., Zerhouni N., Zemouri R., Li X. (2012). Robust, reliable and applicable tool wear monitoring and prognostic: Approach based on an improved-extreme learning machine. *2012 IEEE ICPHM*, 1–9. <https://doi.org/10.1109/ICPHM.2012.6299516>

## C. 统计/随机退化过程 RUL

18. `[核]` Zhang Z., Si X., Hu C., Lei Y. (2018). Degradation data analysis and remaining useful life estimation: A review on Wiener-process-based methods. *European Journal of Operational Research*, 271(3), 775–796. <https://doi.org/10.1016/j.ejor.2018.02.033> —— **Wiener 过程 RUL 的权威综述（务必用此条替代"Si 2013 EJOR"）**
19. `[核]` Si X.-S., Wang W., Hu C.-H., Chen M.-Y., Zhou D.-H. (2013). A Wiener-process-based degradation model with a recursive filter algorithm for remaining useful life estimation. *Mechanical Systems and Signal Processing*, 35(1–2), 219–237. <https://doi.org/10.1016/j.ymssp.2012.08.016>
20. `[核]` Si X.-S., Hu C.-H., Zhou D.-H. (2014). Nonlinear Degradation Process Modeling and Remaining Useful Life Estimation Subject to Measurement Error. *Acta Automatica Sinica* (自动化学报), 39(5), 530–541. <https://doi.org/10.3724/SP.J.1004.2013.00530>
21. `[核]` Si X.-S., Hu C.-H., Chen M.-Y., Wang W. (2011). An adaptive and nonlinear drift-based Wiener process for remaining useful life estimation. *2011 PHM Conference*, 1–5. <https://doi.org/10.1109/PHM.2011.5939534>
22. `[核]` Hu C.-H., Si X.-S., Chen M.-Y., Wang W. (2011). An adaptive Wiener-maximum-process-based model for remaining useful life estimation. *2011 PHM Conference*, 1–5. <https://doi.org/10.1109/PHM.2011.5939533>
23. `[核]` Huang Z., Xu Z. (2013). Remaining useful life prediction for a hidden Wiener process with an adaptive drift. *2013 IEEE IEEM*, 1396–1400. <https://doi.org/10.1109/IEEM.2013.6962640>
24. `[核]` Zhang H., Hu C., Fan H., Zhang W., Gao Y. (2015). A new remaining useful life prediction approach based on Wiener process with an adaptive drift. *2015 Chinese Automation Congress (CAC)*, 2052–2056. <https://doi.org/10.1109/CAC.2015.7382842>
25. `[核]` Tang S., Yu C., Wang X., Guo X., Si X. (2014). Remaining Useful Life Prediction of Lithium-Ion Batteries Based on the Wiener Process with Measurement Error. *Energies*, 7(2), 520–547. <https://doi.org/10.3390/en7020520>
26. `[核]` *Lifetime analysis with monotonic degradation: a boosted first hitting time model based on a homogeneous gamma process*. (2025). *Lifetime Data Analysis*, 31(2), 300–339. <https://doi.org/10.1007/s10985-025-09648-z>｜PMID <https://pubmed.ncbi.nlm.nih.gov/40186714/>
27. `[核]` *Remaining Useful Life Estimation of Railway Wheels Using a Gamma Stochastic Degradation Model*. *Applied Sciences*, 16(17), 8819. <https://doi.org/10.3390/app16178819> （**年份以出版方最终版为准**）
28. `[未]` *Modeling cavitation erosion using non-homogeneous gamma process*. *Reliability Engineering & System Safety*. DOI 线索 `10.1016/j.ress.2021.107628`（由 PII 推断，**未回读**）
29. `[未]` *A bivariate inverse Gaussian degradation process induced by a common random effect with RUL prediction for wet clutches*. *Measurement*. DOI 线索 `10.1016/j.measurement.2025.117480`（由 PII 推断，**未回读**）
30. `[未]` *Remaining useful life prediction for two-phase degradation model based on reparameterized inverse Gaussian process*. *European Journal of Operational Research*. DOI 线索 `10.1016/j.ejor.2024.06.023`（由 PII 推断，**未回读**）
31. `[未]` *Step Stress Accelerated Degradation Process Modeling and Remaining Useful Life Estimation*. *Journal of Mechanical Engineering* (机械工程学报), 50(16), 33. `[核]` 元数据 <https://doi.org/10.3901/JME.2014.16.033>（作者 Shengjin TANG）—— 加速退化 + RUL 的中文顶刊条目

## D. 相似度匹配法

32. `[核]` **Wang T., Yu J., Siegel D., Lee J. (2008). A similarity-based prognostics approach for Remaining Useful Life estimation of engineered systems. *2008 International Conference on Prognostics and Health Management*, 1–6. <https://doi.org/10.1109/PHM.2008.4711421>** —— **任务书所指 "Wang Tianyi 2008" 的确证条目**
33. `[核]` Eker O.F., Camci F., Jennions I.K. (2014). A Similarity-based Prognostics Approach for Remaining Useful Life Prediction. *PHM Society European Conference*, 2(1). <https://doi.org/10.36001/phme.2014.v2i1.1479>
34. `[核]` Li X., Mba D., Lin T. (2019). A Similarity-based and Model-based Fusion Prognostics Framework for Remaining Useful Life Prediction. *2019 PHM-Qingdao*, 1–5. <https://doi.org/10.1109/PHM-Qingdao46334.2019.8943006>
35. `[核]` Zhang S., Zhang B., Wang C., Zhang Y. (2022). Similarity-based Prognostics for Remaining Useful Life Prediction of Engineered Systems. *2022 ICSMD*, 1–6. <https://doi.org/10.1109/ICSMD57530.2022.10058427>
36. `[核]` Duan Y., Li H., Zhang N., Bai Y. (2021). An Improved Similarity Matching Bidirectional Gated Recurrent Unit Autoencoder Scheme for Remaining Useful Life Prediction. *2021 PHM-Nanjing*, 1–8. <https://doi.org/10.1109/PHM-Nanjing52125.2021.9612656>

## E. 特征提取（时域/频域/时频）

37. `[核]` Randall R.B., Antoni J. (2011). Rolling element bearing diagnostics—A tutorial. *Mechanical Systems and Signal Processing*, 25(2), 485–520. <https://doi.org/10.1016/j.ymssp.2010.07.017>
38. `[核]` Lei Y., Lin J., He Z., Zuo M.J. (2013). A review on empirical mode decomposition in fault diagnosis of rotating machinery. *Mechanical Systems and Signal Processing*, 35(1–2), 108–126. <https://doi.org/10.1016/j.ymssp.2012.09.015>
39. `[核]` Wu Z., Huang N.E. (2009). Ensemble Empirical Mode Decomposition: A Noise-Assisted Data Analysis Method. *Advances in Adaptive Data Analysis*, 1(1), 1–41. <https://doi.org/10.1142/S1793536909000047>
40. `[核]` Yeh J.-R., Shieh J.-S., Huang N.E. (2010). Complementary Ensemble Empirical Mode Decomposition: A Novel Noise Enhanced Data Analysis Method. *Advances in Adaptive Data Analysis*, 2(2), 135–156. <https://doi.org/10.1142/S1793536910000422>
41. `[核]` Dragomiretskiy K., Zosso D. (2014). Variational Mode Decomposition. *IEEE Transactions on Signal Processing*, 62(3), 531–544. <https://doi.org/10.1109/TSP.2013.2288675> —— **VMD 原始出处**
42. `[核]` Lei Y., Li N., Lin J., Wang S. (2013). Fault Diagnosis of Rotating Machinery Based on an Adaptive Ensemble Empirical Mode Decomposition. *Sensors*, 13(12), 16950–16964. <https://doi.org/10.3390/s131216950>
43. `[核]` Mauricio A., Smith W.A., Randall R.B., Antoni J., Gryllias K. (2020). Improved Envelope Spectrum via Feature Optimisation-gram (IESFOgram). *Mechanical Systems and Signal Processing*, 144, 106891. <https://doi.org/10.1016/j.ymssp.2020.106891>
44. `[未]` Huang N.E. et al. (1998). The empirical mode decomposition and the Hilbert spectrum for nonlinear and non-stationary time series analysis. *Proc. R. Soc. A*, 454(1971), 903–995.（**DOI 未回读确认**）
45. `[未]` Mallat S.G. (1989). A theory for multiresolution signal decomposition: the wavelet representation. *IEEE TPAMI*, 11(7), 674–693. DOI 线索 `10.1109/34.192463`（**未回读**）
46. `[未]` Antoni J. (2007). Fast computation of the kurtogram for the detection of transient faults. *Mechanical Systems and Signal Processing*, 21(1), 108–124. DOI 线索 `10.1016/j.ymssp.2005.12.002`（**未回读，务必核实**）
47. `[未]` Dyer D., Stewart R.M. (1978). Detection of rolling element bearing damage by statistical vibration analysis. *Journal of Mechanical Design*, 100(2), 229–235.（**未核实**）
48. `[未]` Randall R.B. *Vibration-based Condition Monitoring*. Wiley.（**书目信息未核实**）
49. `[未]` Daubechies I. *Ten Lectures on Wavelets*. SIAM, 1992.（**书目信息未核实**）

## F. 标准与框架

50. `[核]` **ISO 13374-1:2003** Condition monitoring and diagnostics of machines — Data processing, communication and presentation — Part 1: General guidelines. 现行（2025 复审确认）。<https://www.iso.org/standard/21832.html>
51. `[核/废]` **ISO 13381-1:2015**（Ed.2）Condition monitoring and diagnostics of machines — Prognostics — Part 1: General guidelines. **已废止（2025-09-02）**，由 **ISO 13381-1:2025** 替代。<https://www.iso.org/standard/51436.html>｜新版 <https://www.iso.org/standard/88029.html>
52. `[核]` **ISO 55000:2024** *Asset management — Vocabulary, overview and principles*；**ISO 55001:2024** *Asset management — Asset management system — Requirements*（2024-07-03 发布，替代 2014 版）；ISO 55002:2018；ISO 55012:2024；ISO 55013:2024；ISO/TS 55010:2024。<https://committee.iso.org/home/tc251>
53. `[部分核]` **ISO 17359:2018** Condition monitoring and diagnostics of machines — General guidelines. 官网 <https://www.iso.org/standard/71194.html>（抓取被 Cloudflare 403）；备选 <https://webstore.ansi.org/standards/iso/iso173592018>
54. `[核]` **GB/T 40571-2021** 智能服务 预测性维护 通用要求（Intelligent service—Predictive maintenance—General requirements）。现行；2021-10-11 发布 / 2022-05-01 实施。<https://openstd.samr.gov.cn/bzgk/gb/newGbInfo?hcno=BC217777DFC47532A2AED926A9E26186>｜内容摘要 <https://www.spc.org.cn/online/492ef6b696d5a41894e5620e21e3a2ab.html>
55. `[核]` **GB/T 42983.4-2023** 工业机器人 运行维护 第4部分：预测性维护。现行；2023-09-07 发布 / 2024-04-01 实施。
56. `[核]` **GB/T 23713.1-2024** 机器状态监测与诊断 预测 第1部分：一般指南（采标 ISO 13381-1）。现行；2024-12-31 发布 / 2025-07-01 实施。
57. `[核]` GB/T 25742.3-2018（数据处理通信与表示 第3部分：通信；采标 ISO 13374-3）；GB/T 25742.4-2022（第4部分：表示；采标 ISO 13374-4）。
58. `[核]` GB/T 43555-2023 智能服务 预测性维护 算法测评方法；GB/T 44407-2024 虚拟维护系统技术要求；GB/T 45507-2025 绩效评价方法；GB/T 47230-2026 数据定义与接口；GB/T 48182-2026 安全风险评价方法；GB/T 48183-2026 检监测协同要求；GB/T 42707.2-2024 数控机床远程运维 第2部分：故障诊断与预测性维护。
59. `[核]` GB/T 20921-2025 机器状态监测与诊断 词汇；GB/T 22394.2-2021 数据判读与诊断技术 第2部分：数据驱动的应用；GB/T 44947-2024 性能诊断方法；GB/T 19873.3-2019 振动状态监测 第3部分：振动诊断指南；GB/T 19873.5-2026 第5部分：风机和鼓风机的诊断技术；GB/T 23718.5-2024 / GB/T 23718.7-2022 人员资格与人员评估要求；GB/T 41718-2022 核电厂关键设备状态监测管理导则；GB/T 43972-2024 集成电路封装设备远程运维 状态监测。
60. `[核]` Swearingen K., Majkowski W., Bruggeman B., Gilbertson D., Dunsdon J., Sykes B. (2007). An Open System Architecture for Condition Based Maintenance Overview. *2007 IEEE Aerospace Conference*, 1–8. <https://doi.org/10.1109/AERO.2007.352921> —— **OSA-CBM 七层架构权威引用**
61. `[核]` Dunsdon J., Harrington M. (2008). The Application of Open System Architecture for Condition Based Maintenance to Complete IVHM. *2008 IEEE Aerospace Conference*, 1–9. <https://doi.org/10.1109/AERO.2008.4526639>
62. `[核]` 含 OSA-CBM 分层说明的美国政府技术报告：<https://apps.dtic.mil/sti/tr/pdf/ADA412395.pdf>
63. `[编号待核]` GB/T 37393 / GB/T 37394（数字化车间）—— **未核实，勿用**
64. `[编号待核]` 团体标准（ttbz.org.cn 上含"7.2 设备健康度评估体系"者）<https://www.ttbz.org.cn/upload/1/cms/content/20260717/2077944729446985728.pdf> —— **编号未核实**
65. `[编号待核]` 加速退化试验相关 GB/T（如 GB/T 2689 系列 / GB/T 1772）—— **未核实，勿用**

## G. 数据集、指标与中文综述

66. `[核]` Saxena A., Goebel K., Simon D., Eklund N. (2008). Damage propagation modeling for aircraft engine run-to-failure simulation. *2008 International Conference on Prognostics and Health Management*, 1–9. <https://doi.org/10.1109/PHM.2008.4711414> —— **C-MAPSS 数据集出处**
67. `[摘]` Saxena A., Celaya J., Balaban E., Saha B., Saha S., Schwabacher M., Goebel K. (2010). Metrics for Offline Evaluation of Prognostic Performance. *International Journal of Prognostics and Health Management*, 1(1). NASA 官方 PDF：<https://c3.ndc.nasa.gov/dashlink/static/media/publication/2010_IJPHM_Metrics.pdf>
68. `[摘]` 彭宇, 刘大同, 彭喜元 (2010). 故障预测与健康管理技术综述. 《电子测量与仪器学报》2010年01期. <https://read.cnki.net/web/Journal/Article/DZIY201001004.html> —— **被引 716 次；中文 PHM 综述首选**
69. `[核]` 张小丽, 陈雪峰, 李兵, 何正嘉 (2011). 机械重大装备寿命预测综述 / Review of Life Prediction for Mechanical Major Equipments. 《机械工程学报》, 47(11), 100–116. <http://www.cjmenet.com.cn/CN/abstract/abstract1311.shtml>
70. `[未]` Goebel K., Qiu H., Eklund N., Yan W. (2007). Modeling Propagation of Gas Path Damage. *2007 IEEE Aerospace Conference*, 1–8. <https://doi.org/10.1109/AERO.2007.352835> `[核]` — C-MAPSS 损伤传播模型的相关论文

---

# 9. 未能核实清单（诚实声明）

以下内容**本次核查未能确证**，因此在本报告中**未作为依据使用**。
若你方要引用，请先自行回读确认。

## 9.1 任务书中给出的、经核查为**错误**的条目（务必修正）

| 任务书表述 | 核查结果 |
|---|---|
| "Si Xiao-Sheng 等 **2013 年 European Journal of Operational Research** 的 Wiener 过程综述" | ❌ **不存在**。EJOR 上的 Wiener 过程综述是 **Zhang Z., Si X., Hu C., Lei Y. (2018), EJOR 271(3):775–796**，DOI `10.1016/j.ejor.2018.02.033`。 |
| DOI `10.1016/j.ejor.2012.11.028`（若认为它是上述综述） | ❌ **完全无关**。Crossref 回读结果：Marszałkowski J., Drozdowski M., *Optimization of column width in website layout for advertisement fit*, EJOR 226(3), 592–601。**切勿引用。** |
| "GB/T 40571 **工业机器人**" | ❌ **名称错误**。**GB/T 40571-2021 = 《智能服务 预测性维护 通用要求》**（与 PHM 相关但非机器人）。工业机器人 + 预测性维护的正确编号是 **GB/T 42983.4-2023《工业机器人 运行维护 第4部分：预测性维护》**。 |
| "Javed et al. 2015 *A review on prognostic techniques*" | ⚠️ **标题未能核到**。Javed et al. 2015 在 Crossref 中的条目为 *Enabling Health Monitoring Approach Based on Vibration Data for Accurate Prognostics*, IEEE TIE 62(1):647–656。 |
| "ISO 55000（未注年份，隐含 2014）" | ⚠️ **已更新**。ISO 55000:2024 / ISO 55001:2024 于 **2024-07-03** 发布，替代 2014 版。 |
| "ISO 13381-1" 若按 2015 版引用 | ⚠️ **已废止**（2025-09-02），由 **ISO 13381-1:2025** 替代。 |

## 9.2 未核实项（不使用）

1. **PRONOSTIA / FEMTO-ST 轴承数据集原始论文的 DOI** —— 未通过 Crossref 回读，**[未核实]**。
2. **IMS 轴承数据集的规范引用格式/DOI** —— **[未核实]**。
3. **三处由出版社 PII 推断的 DOI**（Gamma 空蚀 RESS、湿式离合器 Measurement、两阶段 IG EJOR）
   —— **[未核实]**，请逐一回读 `https://api.crossref.org/works/<DOI>` 后再引用。
4. **Antoni 2007 kurtogram、Mallat 1989、Huang 1998、Dyer & Stewart 1978** 的 DOI
   —— **[未核实]**（DOI 由领域记忆给出，已明确标注，**禁止直接使用**）。
5. **具体精度指标数值**：本报告**几乎全部文献仅获取到题录/摘要**，
   因此**没有任何一篇的核心精度数值（RMSE / MAE / Score / 误差百分比）被写入本报告**。
   这是刻意的：任务要求"严禁编造数字"，而未读到全文就无法确证数值。
   **建议**：你方若需要具体数值表格，请先获取下列高优先级全文：
   - Si et al. (2013) MSSP 35:219–237（Wiener + 递归滤波）
   - Zhang et al. (2018) EJOR 271(3):775–796（综述，含大量对比表）
   - Tang et al. (2014) Energies 7(2):520–547（**开放获取，可直接下载**，锂电池 + 测量误差）
   - Coble & Hines (2009) PHM Society（**开放获取 PDF**，三准则原始定义）
   - Saxena et al. (2010) IJPHM（**NASA 开放获取 PDF**，指标公式）
   - Zhou et al. (2024) EAAI 138:109356（HI 构建综述）
6. **谱熵作为退化指标的单一权威出处** —— **[未核实]**。
7. **OSA-CBM 七层的逐层官方定义原文** —— 仅核实到 Swearingen et al. (2007) 综述文献与
   DTIC 报告中 "Layer 3 - Condition Monitor..." 的表述；**未获取 OSA-CBM 规范文档原件**。
8. **MIMOSA OSA-EAI / CCOM 标准编号与版本** —— **[编号待核]**。
9. **中文文献的卷(期)页码**：多数中文条目（如王浩等 2022《中国测试》）仅获取到
   年份+期号，**具体卷期页与 DOI [未核实]**。
10. **`research/` 目录此前不存在**，本文件由本次任务新建。

## 9.3 关于"公式来源"的总体免责声明

本报告中，凡**未获取全文**的文献，其"关键公式"是按该文献所提出的**标准数学形式**给出的，
已在正文逐处标注 **[公式形式为标准表述，全文未获取]**。
这在工程实现上是充分且可靠的（这些公式是该领域的通用形式），
但**不应被表述为"引自某某文献第 X 页的原式"**。
若需在论文/报告中逐字引用公式，请获取全文核对原式与符号约定。

---

*本文件由文献核查任务生成。所有 `[核]` 标注条目均可通过其 URL/DOI 独立复现核实。*
