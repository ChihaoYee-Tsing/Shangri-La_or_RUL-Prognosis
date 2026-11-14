# 20 · 如何使用 C-MAPSS 数据集（本仓库实操指南）

> 目标：把 NASA C-MAPSS 放到正确位置，用本仓库的加载/训练/评测流程跑出可复现的指标。
> 前置：Python 3.9+ 与 numpy；全部命令在**仓库根目录**执行。
> 相关实现：`algo/phm/dataio.py`（加载）、`algo/phm/train.py`（评测）、`algo/phm/serve.py`（HTTP 训练接口）、`docs/03`（评测协议）。

---

## 1. 先理解本仓库对 C-MAPSS 的假设

| 项 | 要求 |
| --- | --- |
| 文件命名 | `train_FD001.txt`、`test_FD001.txt`、`RUL_FD001.txt`（区分大小写，`FD001`–`FD004`） |
| 文件格式 | 空格分隔、无表头；**每行 26 列** = `unit, cycle, op1, op2, op3, s1…s21` |
| 放置目录 | 建议 `algo/datasets/CMAPSS/`（该目录已在 `.gitignore`，不会误提交） |
| 加载后形状 | 每个单元 `(T, 24)`：去掉 `unit` 和 `cycle`，保留 3 工况 + 21 传感器（`ds.n_sensors = 21`，`X.shape[1] = 24`） |
| 测试集 RUL | `RUL_FDxxx.txt` 每行一个数，行数必须等于测试单元数 |
| 标签 | 训练单元按"剩余周期"构造；测试单元用官方 RUL；RUL 截断上限默认 **125 cycle** |

> 代码位置：`_parse_cmapss_file` / `load_cmapss`（`algo/phm/dataio.py:26,53`）。

---

## 2. 拿到数据

优先用官方包（约 12.4 MB，含 FD001–FD004 的 train/test/RUL）：

| 来源 | 地址 |
| --- | --- |
| NASA 官方（CMAPSSData.zip） | <https://data.nasa.gov/docs/legacy/CMAPSSData.zip> |
| Zenodo 镜像（带 DOI） | <https://zenodo.org/records/15346912/files/CMAPSSData.zip?download=1> |

解压后只需要 `train_FD001.txt` 等 6–12 个文本文件，放到：

```
algo/datasets/CMAPSS/
├── train_FD001.txt
├── test_FD001.txt
└── RUL_FD001.txt          ← 先只放 FD001 即可
```

> ⚠️ 如果校园网/网络无法直连，也可以先用**第 3 步的合成数据**跑通流程，等拿到真实文件再替换。

---

## 3. 没有真实数据时：生成"同格式"合成数据先跑通

仓库自带按官方格式写文件的工具（`phm.simulate.write_cmapss`）：

```powershell
cd <PHM>
python tools/check_cmapss.py --make-synthetic algo/datasets/_synthetic_cmapss --subset FD001 --check
```

输出会列出生成的三个文件与解析结果。它生成的是**仿真数据**，只用于验证流程/回归测试，**不能**作为论文基准结论。

---

## 4. 校验数据目录（强烈建议先做）

```powershell
python tools/check_cmapss.py --data-dir algo/datasets/CMAPSS --subset FD001
```

期望看到类似：

```
[ok] FD001 解析成功
     训练单元 100 个 / 20631 行；测试单元 100 个 / 13096 行
     矩阵列数 24（= 3 工况 + 21 传感器）；RUL 标签 100 个
     RUL 范围：min=7  max=145  mean=...
```

若报错：见第 8 节排错表。

---

## 5. 跑训练/评测

### 5.1 快速冒烟（1–2 分钟）

```powershell
cd <PHM>\algo
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 `
  --model wiener --epochs 1 --out artifacts/cmapss-smoke
```

### 5.2 完整基准（传统模型，几分钟）

```powershell
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 `
  --model mean,wiener,pf,similarity --epochs 1 --out artifacts/cmapss-baseline
```

### 5.3 含深度学习（较慢，20–60 分钟量级，视机器而定）

```powershell
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 `
  --model all --epochs 8 --window 30 --out artifacts/cmapss-all
```

结果在 `algo/artifacts/cmapss-*/metrics.json`（每个模型一行：RMSE/MAE/NASA Score/α-λ/PICP/MPIW）
与 `predictions.json`（逐单元预测，便于画图/误差分析）。

### 5.4 通过 HTTP 服务训练（Java 侧同款入口）

```powershell
# 启动服务
cd <PHM>\algo
python -m phm.serve --port 9100

# 另开终端：提交训练任务（注意 dataDir/subset 必须传）
curl.exe -X POST http://127.0.0.1:9100/api/v1/model/train `
  -H "Content-Type: application/json" `
  -d "{\"dataset\":\"cmapss\",\"dataDir\":\"datasets/CMAPSS\",\"subset\":\"FD001\",\"model\":\"wiener,pf\"}"

# 查询进度（返回 taskId 后）
curl.exe "http://127.0.0.1:9100/api/v1/model/train-status?taskId=<taskId>"
```

> 2026-10 修复：`dataDir/subset` 已透传到训练 CLI；`dataset=cmapss` 但不传 `dataDir` 会直接返回 400。
> 服务默认只监听回环地址；训练接口只允许 POST，且有并发/任务保留上限（见 `docs/05` 附录 E）。

---

## 6. 结果怎么读

| 指标 | 含义 | 注意 |
| --- | --- | --- |
| RMSE / MAE | 点估计误差（cycle） | 点估计用**中位数**，不是均值 |
| NASA Score | 对"高估 RUL"指数惩罚 | 单个高估离群点即可主导总分，必须与 RMSE 成对报告 |
| PICP | 区间覆盖率（名义 0.90） | 覆盖率必须与 MPIW 一起看：宽区间容易"覆盖率高" |
| MPIW | 平均区间宽度 | 相对 RUL 截断上限（125）看比例 |
| α-λ | 区间拐点诊断 | 越接近名义水平越好 |

**基准数字（当前合成 FD001 风格数据，非真实 C-MAPSS）**：公平均值基线 RMSE 37.2；Wiener 30.7（PICP .825）；
独立共形 1.000 / MPIW 114.5（过覆盖）；PF 29.5；CNN 22.7。真实 C-MAPSS 上尚**未**完成复现，不能引用这些数字作为真实基准。

---

## 7. 重要限制（必须知道）

1. **只有 FD001 适合当前融合逻辑**：FD001 是单一工况；FD002/FD004 有 **6 种运行工况**，而当前 `fusion_stats()` 用全局标准化，会把"工况变化"误当退化。
   → FD002/FD004 必须先做**工况分层归一化/工况识别**，否则结果有偏（`docs/18` 第 11 项，未完成）。
2. **传感器筛选**：C-MAPSS FD001 有若干**常量传感器**（如 s1、s5、s6、s16 等在不同子集恒定），
   `compose_degradation(informative_only=True)` 会用 `SENSORS` 表的信息量标记剔除；不同子集的常量通道不同，跨子集比较前要确认。
3. **RUL 截断**：默认 `clip=125`，与多数文献一致；改变 clip 会改变所有指标，报告时必须写明。
4. **本仓库的 C-MAPSS 路径当前只验证到"能加载 + 能跑通"**；真实基准性能需要你本地跑完后记录（建议填 `docs/03` 的记录表）。

---

## 8. 排错表

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `FileNotFoundError: train_FD001.txt` | 目录/文件名不对 | 放到 `algo/datasets/CMAPSS/`，文件名精确匹配 |
| `未解析到有效数据行（期望每行 26 列）` | 文件不是空格分隔 26 列，或放成了 CSV/Excel | 用官方 `.txt`；`check_cmapss.py` 会指出具体文件 |
| `测试单元数与 RUL 行数不一致` | RUL 文件行数错/测试文件被截断 | 重新解压官方包，不要手工改行数 |
| 训练报 `--dataset cmapss 需要 --data-dir` | 未传 `--data-dir` | 加 `--data-dir datasets/CMAPSS` |
| HTTP 训练返回 400 `dataset=cmapss 时必须提供 dataDir` | 请求缺 `dataDir` | JSON 里加 `"dataDir":"datasets/CMAPSS"` |
| 训练很慢/内存高 | 深度学习窗口展开 | 先用 `--model mean,wiener,pf`；NN 用较小 `--n-train`/`--epochs` |
| FD002/FD004 结果异常差 | 多工况未归一化 | 当前不要用 FD002/FD004 下结论 |

---

## 9. 一页命令速查

```powershell
# 合成数据冒烟
python tools/check_cmapss.py --make-synthetic algo/datasets/_synthetic_cmapss --check

# 真实数据校验
python tools/check_cmapss.py --data-dir algo/datasets/CMAPSS --subset FD001

# 训练评测
cd algo
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model wiener --epochs 1
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model all --epochs 8
```
