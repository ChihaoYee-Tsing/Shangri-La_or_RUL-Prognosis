# GitHub 仓库发布与协作指南

> 仓库：<https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis>
> 目标：把本地 `phm-system/` 作为仓库根目录，一次性推送并保持后续可协作。

## 1. 前置条件

| 依赖 | 检查 | 安装 |
| --- | --- | --- |
| Git | `git --version` | `winget install -e --id Git.Git`（装完**重开终端**） |
| GitHub 账号 | — | 需要对该仓库有写权限 |

> 本项目所有 `.cmd` 都是纯 ASCII，`.ps1` 也是 ASCII，避免 Windows 代码页问题。

## 2. 首次推送（推荐：双击脚本）

双击仓库根目录的 **`推送github.cmd`**，等价于：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1
```

脚本会依次执行：

1. 检查 `git` 是否存在（缺失则提示 winget 安装命令并退出）；
2. 若无 `.git` → `git init -b main`；
3. 若未配置 `user.name/email` → 写入仓库级配置（不污染全局）；
4. 添加/更新 `origin` 为上面的仓库地址；
5. `git add -A` + 首次 commit（含 `README`、`docs`、`algo`、`demo`、`yudao`、`tools`、CI 配置）；
6. `git push -u origin main`。

只想看会执行什么、不真正推送：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -DryRun
```

## 3. 认证方式（三选一）

1. **Git Credential Manager（推荐，Windows 自带）**：首次 `push` 会弹出浏览器登录，登录后自动保存。
2. **Personal Access Token**：
   ```powershell
   git config credential.helper manager
   # push 时用户名填 GitHub 用户名，密码填 PAT（需 repo 权限）
   ```
3. **SSH**：
   ```powershell
   ssh-keygen -t ed25519 -C "your@email"
   # 把 ~/.ssh/id_ed25519.pub 加到 GitHub → Settings → SSH keys
   git remote set-url origin git@github.com:ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis.git
   ```

## 4. 日常更新

```powershell
cd <PHM>
git add -A
git commit -m "feat(demo): 设备对比视图 + 评估窗口"
git push
```

## 5. 仓库设置建议（在 GitHub 网页上）

- **Actions**：`.github/workflows/ci.yml` 已就绪，推送后自动跑「Python 270 项单测 + JS 语法 + 参数产物一致性」；首次可能因默认分支不是 `main` 而不触发，确认默认分支为 `main`。
- **Topics**：`phm`、`predictive-maintenance`、`rul`、`yudao`、`spring-boot`、`vue3`、`reliability-engineering`。
- **Description**：设备健康度评估与剩余寿命预测系统（yudao 实验室中控扩展，论文驱动 + 可解释）。
- 可选：`main` 分支保护（要求 PR + CI 通过）。

## 6. 常见错误

| 报错 | 原因 / 处理 |
| --- | --- |
| `git: command not found` | 未安装 Git → `winget install -e --id Git.Git`，重开终端 |
| `Authentication failed` | 用 PAT 或 GCM 登录；确认账号对仓库有写权限 |
| `! [rejected] main -> main (fetch first)` | 远端已有提交 → `git pull --rebase origin main` 后 `git push` |
| `fatal: remote origin already exists` | 脚本已处理（`set-url`）；手工执行时用 `git remote set-url origin ...` |
| 中文文件名显示乱码 | 仓库统一 UTF-8；Windows 上设置 `git config core.quotepath false` |
| 文件过大被拒 | 本仓库 `dist/`、`artifacts/`、`yudao-src/`、`algo/datasets/` 已在 `.gitignore` 排除 |
| `LF will be replaced by CRLF` | 正常提示；`.gitattributes` 已把 `.cmd/.ps1` 固定为 CRLF |

## 7. 提交信息约定（可选）

`feat(范围): 摘要` / `fix(范围): 摘要` / `docs: 摘要` / `chore: 摘要`，
范围示例：`algo`、`demo`、`yudao`、`docs`、`tools`。
