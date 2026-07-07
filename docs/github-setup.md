# GitHub 仓库配置说明

目标仓库：

```text
https://github.com/evancoder-1111/ai-learning
```

这个仓库用于长期保存 AI 转型学习路径的代码、文档、部署手册、阶段复盘和作品集材料。

## 1. 当前本机状态

已确认：

- Git 可用。
- Git 全局用户名：`zhangteng`。
- Git 全局邮箱：`evancoder@163.com`。
- GitHub 账号：`evancoder-1111`。
- 远程仓库建议使用：`ai-learning`。

还需要你确认或配置：

- GitHub CLI `gh` 当前未安装。
- 本机是否已经通过 HTTPS、SSH 或 GitHub CLI 登录 GitHub，需要实际 push 时验证。

## 2. 推荐仓库结构

```text
ai-learning/
  README.md
  docs/
    deployment-guide.md
    code-walkthrough.md
    learning-roadmap.md
    portfolio-checklist.md
    week-01-java-manager-to-ai-engineering.md
  llm-gateway/
    src/
    tests/
    Dockerfile
    docker-compose.yml
    README.md
  .github/
    workflows/
      llm-gateway-ci.yml
```

后续阶段建议继续放在同一个仓库中：

```text
rag-demo/
agent-workflow/
llmops-deploy/
industry-solution/
resume/
```

## 3. 本地 Git 初始化

如果目录还不是 Git 仓库：

```powershell
cd C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench
git init
git branch -M main
git remote add origin https://github.com/evancoder-1111/ai-learning.git
```

如果 `origin` 已存在但地址不对：

```powershell
git remote set-url origin https://github.com/evancoder-1111/ai-learning.git
```

检查：

```powershell
git remote -v
git status --short --branch
```

## 4. 首次提交和推送

```powershell
git add .
git commit -m "feat: add ai transition workbench"
git push -u origin main
```

如果 push 时要求登录，推荐二选一。

## 5. 认证方式 A：GitHub CLI

安装 GitHub CLI：

```powershell
winget install --id GitHub.cli
```

登录：

```powershell
gh auth login
```

推荐选择：

- GitHub.com
- HTTPS
- Login with a web browser

登录后验证：

```powershell
gh auth status
git push -u origin main
```

## 6. 认证方式 B：SSH

生成 SSH key：

```powershell
ssh-keygen -t ed25519 -C "evancoder@163.com"
```

查看公钥：

```powershell
Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub
```

把公钥添加到 GitHub：

```text
GitHub -> Settings -> SSH and GPG keys -> New SSH key
```

改 remote：

```powershell
git remote set-url origin git@github.com:evancoder-1111/ai-learning.git
ssh -T git@github.com
git push -u origin main
```

## 7. 不建议的方式：把 Token 写进仓库

不要把 Personal Access Token、API Key、密码写入：

- 代码文件
- Markdown 文档
- `.env`
- Git remote URL
- GitHub Actions workflow 明文环境变量

如果后续 GitHub Actions 需要调用模型 API，应使用：

```text
GitHub repo -> Settings -> Secrets and variables -> Actions -> New repository secret
```

例如：

```text
OPENAI_API_KEY
```

## 8. GitHub Actions

当前已配置：

```text
.github/workflows/llm-gateway-ci.yml
```

触发条件：

- push 到 `main`
- pull request 到 `main`

执行内容：

- 安装 Python 3.12
- 安装 `llm-gateway[dev]`
- 运行 `pytest`
- 编译源码检查语法

首次 push 后，可以在仓库页面查看：

```text
Actions -> LLM Gateway CI
```

## 9. 推荐 GitHub 仓库设置

建议在 GitHub 页面设置：

- About 描述：`Java技术经理转AI应用架构师学习路径与实战项目`
- Topics：`ai-engineering`、`rag`、`agent`、`fastapi`、`llmops`、`java`
- Default branch：`main`
- Visibility：保持 Public，作为作品集展示；如涉及真实客户数据则改 Private。
- Branch protection：后续项目成熟后，要求 CI 通过才能合并。

## 10. 后续阶段协作规则

每个阶段建议遵守：

1. 新建阶段目录，例如 `rag-demo/`。
2. 每个阶段必须有 `README.md`。
3. 每个阶段必须有最小可运行命令。
4. 每个阶段必须有测试或验证脚本。
5. 每个阶段结束后更新根目录 `README.md` 和 `docs/portfolio-checklist.md`。
6. 每次阶段成果用清晰 commit message：

```text
feat: add production rag demo
docs: add rag evaluation guide
test: add rag retrieval tests
```
