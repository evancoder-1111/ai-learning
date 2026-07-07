# AI Transition Workbench

这是面向“Java 技术经理 -> AI 应用架构师 / Agent 工程技术经理”的转型工作台。它把 6 个月路线拆成可执行产物，第一阶段先落地一个可运行、可测试、可扩展的 LLM Gateway。

## 当前已实现

- `llm-gateway/`: FastAPI 统一 LLM 调用服务。
- `docs/deployment-guide.md`: LLM Gateway 从本地到 Docker 的完整部署手册。
- `docs/code-walkthrough.md`: LLM Gateway 源码阅读顺序、职责划分和扩展点。
- `docs/github-setup.md`: GitHub 仓库、认证、CI 和后续阶段协作配置。
- `docs/learning-roadmap.md`: 6 个月学习路径和月度验收标准。
- `docs/week-01-java-manager-to-ai-engineering.md`: 第一周学习笔记模板。
- `docs/portfolio-checklist.md`: 作品集、简历和面试输出清单。

## 第一周目标

1. 跑通 Python + FastAPI + pytest + Docker 环境。
2. 理解统一 LLM 网关的价值：多 Provider、统一接口、日志、限流、成本统计。
3. 用 mock provider 完成本地测试，再接入 OpenAI-compatible 或 Ollama。
4. 输出一篇复盘：《Java 技术经理转 AI 应用开发的第一块拼图》。

## 推荐节奏

- 周一到周三：阅读 `llm-gateway` 代码和测试，跑通本地服务。
- 周四到周五：接入一个真实 Provider，比如 Ollama 或 OpenAI-compatible。
- 周末：补充调用链路图、成本统计截图、学习笔记和简历项目描述。

## 下一阶段

完成第一周后，继续做生产级 RAG：文档解析、切片、向量检索、引用溯源和评测集。

## 常用入口

- 部署手册：[docs/deployment-guide.md](docs/deployment-guide.md)
- 代码阅读指南：[docs/code-walkthrough.md](docs/code-walkthrough.md)
- GitHub 配置说明：[docs/github-setup.md](docs/github-setup.md)
- 网关说明：[llm-gateway/README.md](llm-gateway/README.md)
- API 文档：服务启动后访问 http://127.0.0.1:8000/docs
