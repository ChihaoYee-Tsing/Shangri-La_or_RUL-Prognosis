# GitHub Releases 发布说明（如何写、怎么写好）

> 适用仓库：<https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis>
> 本文说明：Release 是什么、怎么发、发布说明怎么写、附件放什么、版本号怎么定。

## 1. Release 是什么

GitHub 的 **Release** 是「一个被打上 tag 的版本快照」+「一段发布说明」+「若干附件（Assets）」。
对导师/评审而言，Release 页面是最容易看懂的一页：**这个版本做了什么、怎么跑、有哪些文件可下载**。

一个 Release 由三部分组成：

| 组成 | 说明 |
| --- | --- |
| **Tag** | 指向某个 commit 的版本号，如 `v1.2.0`（建议 annotated tag） |
| **Title** | 版本标题，如 `v1.2.0 · 演示看板七项增强 + Java 模块首次编译通过` |
| **Notes** | Markdown 发布说明（本文第 4 节给模板）+ **Assets**（zip、docx 等附件） |

## 2. 两种发布方式

### 2.1 网页方式（最直观，推荐首次使用）

1. 打开仓库 → 右侧 **Releases** → **Create a new release**（或直接访问
   `https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis/releases/new`）；
2. **Choose a tag** 输入 `v1.2.0` → 点 **Create new tag on publish**（目标分支 `main`）；
3. **Release title** 填：`v1.2.0 · 演示看板七项增强 + Java 模块首次编译通过`；
4. **Describe this release** 粘贴 `docs/releases/v1.2.0.md` 的全文（本仓库已备好）；
5. 拖入附件（见第 5 节）：
   - `dist/PHM-项目提交包-v0.1.zip`
   - `dist/PHM-项目提交包-v0.1/汇报文档-设备健康度评估与寿命预测系统-阶段汇报.docx`
   - `dist/导师请看这里.md`
6. 勾选 **Set as the latest release** → **Publish release**。

### 2.2 命令行方式（打 tag 并推送）

```powershell
cd "C:\Users\FTRCCTV\Desktop\big new\phm-system"

# 1) 打 annotated tag（信息会显示在 Release 的 tag 页）
git tag -a v1.2.0 -m "PHM v1.2.0: 演示看板七项增强 + Java 模块首次编译通过"

# 2) 推送 tag 到远端
git push origin v1.2.0
```

推送后再用网页方式第 3–6 步创建 Release（把 tag 选为 `v1.2.0` 即可），或者：

```powershell
# 若安装了 GitHub CLI（可选）
gh release create v1.2.0 --title "v1.2.0 · 演示看板七项增强 + Java 模块首次编译通过" `
  --notes-file docs/releases/v1.2.0.md `
  "dist/PHM-项目提交包-v0.1.zip" `
  "dist/PHM-项目提交包-v0.1/汇报文档-设备健康度评估与寿命预测系统-阶段汇报.docx"
```

> 本仓库提供一键脚本：`推送github.cmd` 的姊妹脚本 `tools/create_release.ps1`
> （`-DryRun` 可先看会执行什么；正式执行会自动打 tag + 推送并打印网页创建链接）。

## 3. 版本号怎么定（语义化版本，阶段交付用 0.x / 1.x）

| 变更类型 | 版本位 | 示例 |
| --- | --- | --- |
| 不兼容的接口/数据结构变更 | **MAJOR**（x.0.0） | `1.0.0 → 2.0.0` |
| 新增功能、向后兼容 | **MINOR**（1.x.0） | `1.2.0 → 1.3.0` |
| 修 bug、文档/脚本修正 | **PATCH**（1.2.x） | `1.2.0 → 1.2.1` |

本项目当前：**v1.2.0**（对应 `CHANGELOG.md` 的 v1.2 条目；v1.0 为首个可交付版本）。
建议：把 CHANGELOG 的每个 `## vX.Y` 对应一个 Release，保持"一处变更、两个视图"（CHANGELOG 给开发者、Release 给评审）。

## 4. 发布说明模板（复制即用）

```markdown
# vX.Y.Z · 一句话主题

> 适用对象 · 发布日期

## 一句话简介
（这个项目是什么：技术栈 + 解决的问题 + 交付形态）

## 本版亮点
### 1. 功能/架构变化
### 2. 修复/适配
### 3. 文档/工程化

## 交付物（Assets）
| 文件 | 说明 |
| --- | --- |
| ... | ... |

## 验证结果
| 项目 | 结果 |
| --- | --- |
| 单元测试 | N 项通过 |
| 静态检查 | ... |
| 编译/构建 | ... |

## 快速开始
（3 条命令以内，双击脚本优先）

## 已知限制（诚实边界）
（没验证过什么、数据来源、口径问题）

## 目录结构 / 许可与引用 / 下一步
```

写作要点：
1. **第一屏讲清"是什么 + 给谁看 + 怎么跑"**，不要先讲技术细节；
2. **亮点用动词开头、可验证**（"编译通过：BUILD SUCCESS" 优于 "编译问题已处理"）；
3. **诚实边界单独一节**：仿真数据、未启动的服务、已知口径缺陷——评审最怕的是"看起来全都好了"；
4. **Assets 表格**写清每个附件是什么、给谁用；
5. 版本之间用 **linked notes**（`Full Changelog: v1.1.0...v1.2.0`）方便对比。

## 5. 附件（Assets）放什么

| 附件 | 是否建议 | 说明 |
| --- | --- | --- |
| 完整交付包 zip | ✅ 必放 | `dist/PHM-项目提交包-v0.1.zip`（约 1 MB，含源码/文档/脚本） |
| 阶段汇报 docx | ✅ 建议 | 导师直接可读 |
| `导师请看这里.md` | ✅ 建议 | 30 分钟阅读指引 |
| 算法服务/看板单文件 | ⚪ 可选 | 演示场景可放 `demo` 单独压缩包 |
| 数据集 | ❌ 不放 | 体积大，按 `docs/03` 自行下载 |

注意：GitHub Release 附件单文件上限 2 GB（免费账号），本仓库远小于该限制；**不要**把 `yudao-src/`（yudao 源码）放进附件，它是第三方代码。

## 6. 发布前检查清单

- [ ] `git status` 干净、`main` 与 `origin/main` 同步；
- [ ] `CHANGELOG.md` 已写本版条目；
- [ ] `dist/` 交付包已重新生成（`python tools/build_submission.py`）并通过 `check_submission.py`；
- [ ] 发布说明中的"验证结果"是**实际跑过**的结果（不是"应该"）；
- [ ] 诚实边界一节已更新（哪些仍未验证）；
- [ ] 附件文件名不含本机路径、不含日期以外的临时后缀。

## 7. 常见错误

| 问题 | 处理 |
| --- | --- |
| `tag already exists` | `git tag -d v1.2.0` 删本地后重打；远端用 `git push origin :refs/tags/v1.2.0` 删除 |
| 忘记推送 tag | `git push origin v1.2.0`（`git push` 默认不推 tag，除非 `--follow-tags`） |
| 发布后发现说明有错 | Release 页右上角 **Edit** 直接改，不需要重新发版 |
| 附件漏了 | **Edit** → 拖入新附件 → **Update release** |
| 想在 Release 里引用代码 | 用固定 commit 的永久链接（`https://github.com/<org>/<repo>/blob/<sha>/...`） |
| 预发布（草稿/alpha） | 发布时勾 **This is a pre-release**；导师验收用稳定版 |

## 8. 长期约定（建议）

1. 每个阶段验收 = 一个 **MINOR** 版本（如 `v1.3.0` 端到端跑通、`v1.4.0` 论文指标）；
2. 每个 Release 对应 `CHANGELOG.md` 一条；
3. 发布说明统一放 `docs/releases/vX.Y.Z.md`，Release 页面粘同一份，保证"仓库内可追溯"；
4. 若仓库公开，可在 README 顶部加版本徽章：
   `![release](https://img.shields.io/github/v/release/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis)`。
