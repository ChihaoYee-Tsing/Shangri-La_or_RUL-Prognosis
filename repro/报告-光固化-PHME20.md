# 光固化复现 · PHM Europe 2020 数据挑战（受阻记录）

> 数据来源：PHM Europe 2020 Data Challenge · Experimental Filtration System
> 参考实现：<https://github.com/zakkum42/phme20-public>（Ince, Sirkeci & Genç 2020，赛中排名第 3）
> 状态：**原始数据不可得，复现未执行。**
> 日期：2026-10-21

---

## 一、结论先行

**这份数据集目前无法获得。** 不是「我没找对地方」，而是四个独立渠道全部失败，
且参考仓库本身明确声明它不含数据。

因此光固化方向的复现**只能停在协议层**：我把协议的每一处细节从官方参考实现里读了出来
（见第四节），但没有任何一行数据可以用来跑。

---

## 二、排查记录

| 渠道 | 具体动作 | 结果 |
|---|---|---|
| 参考仓库 | `git clone --depth 1 zakkum42/phme20-public` | 只有 4 个 `.ipynb` + 3 个 `.xlsx` + 1 个 `.csv`，**无数据** |
| 仓库 `input/` | 目录内仅一个 `.gitignore`，内容为空 | 无数据，也无下载脚本 |
| 仓库 README | 第 7 行原文 | “you shall download challenge dataset and extract that in `input` folder” —— 需自行下载 |
| 赛事官网 | `https://phmeurope.org/2020/data-challenge-2020` | **HTTP 500** |
| 赛事官网（备用路径） | `/2020/datachallenge-2020` | **HTTP 404** |
| PHM Society 数据页 | `https://data.phmsociety.org/phm-europe-2020-data-challenge/` | 连接被意外关闭；此前探测为 **404** |
| Wayback CDX | `phmeurope.org/2020*` 全量列目录 | 53 条记录，`data-challenge-2020` 唯一快照（2026-05-21）**本身即 500**；全站归档中无任何数据集文件，只有主题 CSS/JS/图片 |
| S3 桶（NASA 数据所在同桶） | `phm-datasets.s3.amazonaws.com/?list-type=2` | **HTTP 403**，不允许匿名列举 |
| Zenodo | API 检索 3 组关键词 | 无相关镜像（返回均为无关文献） |
| 网页检索 | 3 组查询（数据集镜像 / 文件名 / 传感器名） | 只找到**论文 PDF**，无数据 |

> 关键一条：Wayback 的 `data-challenge-2020` 快照在**归档当时**就是 500。
> 也就是说这个下载页在被抓取的唯一时刻已经是坏的，从未有过可用的归档副本。

---

## 三、需要的数据是什么形态

从参考实现的读盘代码可直接读出目录结构与列约定：

```
input/
├── Training/
│   ├── Small/      *.csv
│   └── Large/      *.csv
└── Validation/
    ├── Small/      *.csv
    └── Large/      *.csv
```

- 每个 `.csv` = 一次实验，命名含 `ExperimentID`。
- 传感器列 **4 个**：`Flow_Rate`、`Upstream_Pressure`、`Downstream_Pressure`、`Pressure_Drop`。
- **采样率 10 Hz**（代码中 `temp_df['Linear'] / 10.0  # Sampled at 10 Hz`）。
- **`RUL_Max = 150` 秒**。
- 每次实验带元信息 `(size, ratio, profile)`，例如 `{'path': validation_small_path, 'size': 1, 'ratio': 0.475, 'profile': 4}`。
  `profile` 取 1/2/3/9/10/11，`ratio` 取 0.4/0.425/0.45（另有 0.475）。

---

## 四、从参考实现中提取到的协议（不依赖数据，已固化）

这部分是本轮唯一真正拿到的成果。若日后数据到手，可直接照此实现。

### 1. RUL 标注：三种方案

代码里 `ram_list1 = ['Linear']`、`ram_list2 = ['PwL', 'PwL_Fault']`，即三种 RUL 分配：

| 方案 | 做法 |
|---|---|
| `Linear` | 从 `RUL_Max` 起线性递减到寿命末端（中性标注） |
| `PwL` | 分段线性：先用 `Linear`，再把超过 `GLOBAL_INIT_RUL` 的部分**截到 `RUL_Max`**（即早期平台） |
| `PwL_Fault` | 在 `PwL` 之上，用故障起点 `f_index` 重新分段：`f_index` 之前用另一条直线 |

关键实现细节（可直接复用）：

```python
# 10 Hz 采样 → 先除以 10 得到「秒」
temp_df['Linear'] = temp_df['Linear'] / 10.0

# Piecewise Linear (PwL)：早期平台
temp_df['PwL'] = temp_df['Linear'].copy()
temp_df.loc[temp_df['PwL'] > GLOBAL_INIT_RUL, 'PwL'] = GLOBAL_INIT_RUL

# PwL through fault：故障点前换一条线
temp_df['PwL_Fault'] = temp_df['Linear'].copy()
temp_df.iloc[:f_index - 1, temp_df.columns.get_loc("PwL_Fault")] = x_line
```

### 2. 故障起点估计

```python
def fault_estimation(experiment_df, ws=3):   # ws = running-mean 窗宽
```

即：对传感器读数做**窗宽 3 的滑动平均**，在平滑后的轨迹上定位故障起点。
—— 这正是我在五篇合读综述里审出来的「信号平滑」这一隐含变量的具体取值。

### 3. 评价

```python
score = (score1 + score2) / (len(full_train_df.ExperimentID.unique())
                             + len(validation_df.ExperimentID.unique()))
```

**按实验数求平均**，训练集与验证集一并计入，而非按样本行求平均。
这一点极易被复现者写错：若按行平均，长实验会主导总分。

### 4. 其余超参

- 滑动窗口特征：`create_sequence(sequence, window_size)`、`create_dataset_for_experiment(df, ws)`
- 标准化：自定义 `Scaler` 类（`fit`/`transform`），可选多种 `scale_type`
- 工况聚类：`get_kmeans_model(train_df)` —— 用 KMeans 对 `profile+` 分组
- 三个模型分支：RandomForest / CatBoost（`ngboost` 的 `MLE`、`CRPS` 评分）/ GaussianProcess

---

## 五、三条可选路径

| 路径 | 做法 | 代价 | 诚实度 |
|---|---|---|---|
| **A. 等数据** | 由你提供 `input/` 下四个目录的 CSV（哪怕只有 Training/Small） | 你需找到原始文件 | 高。协议已备好，数据到手即可跑 |
| **B. 换数据集** | 用同样「堵塞→压差上升」机理的公开数据替代（如公开的滤芯/膜污染数据集） | 需重新确认是否真有同构数据；目前未找到 | 中。必须在报告中写明「替代」，不得称 PHM20 复现 |
| **C. 合成仿真** | 按 4 传感器 + 150 s + 10 Hz 的协议自建物理化仿真器，跑通全流程 | 工作量可控 | **低**。只能验证「管线能跑」，不能验证任何精度结论 |

我的判断：**B 路径目前没有落地对象**（我没找到同构的公开滤芯数据，且不愿拼凑），
**C 路径的产出不能叫复现**。若要继续，最干净的是 A。

---

## 六、为什么我不先做 C 交差

因为本项目此前的教训已经很清楚：C-MAPSS 的 FD001 实测样本数与 Li 2018 表 1 差 2900 条，
铣刀的 167 刀里 6 个 case 根本不到磨损阈值 —— 这些都是在**真数据**上才暴露的问题。
合成数据会把这些坑全部抹平，产出一份「看起来很漂亮」的报告，然后让人误以为方法在真实设备上可行。

那比不做更有害。

---

## 七、与另两个复现的关系

| | 力测试台（Milling） | 外骨骼（Battery） | 光固化（PHME20） |
|---|---|---|---|
| 数据可得 | ✅ 14 MB | ✅ 200 MB（套娃 6 层） | ❌ **不可得** |
| 状态 | 已完成 | 已完成 | **停在协议层** |
| 报告 | `报告-力测试台-Milling.md` | `报告-外骨骼-Battery.md` | 本文件 |

> 三个设备里唯一「数据本体就有硬缺陷」的是 PHME20 —— 而它恰好是唯一拿不到的那个。
