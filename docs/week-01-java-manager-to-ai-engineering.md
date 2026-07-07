# Java 技术经理转 AI 应用开发的第一块拼图

## 本周结论

AI 应用开发不是简单调用模型 API，而是把模型能力放进企业系统工程：统一入口、权限控制、日志审计、成本统计、失败处理、可观测性和可替换 Provider。

对 Java 技术经理来说，LLM Gateway 是最适合作为第一块拼图的项目，因为它连接了你已有的后端架构能力和 AI 工程能力。

## 本周要理解的 5 个问题

1. 为什么企业不能让每个业务系统直接调用不同模型？
2. Provider 抽象要屏蔽哪些差异：认证、接口协议、模型名、用量字段、错误格式？
3. 为什么结构化 JSON 输出是 Agent 和工作流的基础？
4. 成本统计为什么要从第一天就做，而不是上线后再补？
5. 网关层如何支撑后续 RAG、Agent、评测和治理？

## 本周实践

已实现的 `llm-gateway` 包含：

- `/v1/chat`: 统一聊天调用接口。
- `/v1/usage/summary`: 调用次数、token 和成本统计。
- `/health`: 健康检查和 Provider 列表。
- Provider 类型：mock、OpenAI-compatible、Ollama。
- 内存限流：按客户端和 Provider 控制请求频率。
- 结构化 JSON：当 `response_format=json_object` 时校验并返回 `parsed_json`。

## 简历表达草稿

可以在第 1 月完成后把经历写成：

> 设计并实现统一 LLM Gateway，封装 OpenAI-compatible 与 Ollama 等模型 Provider，提供统一调用、结构化输出、限流、审计日志和成本统计能力，为后续企业知识库 RAG 与 Agent 工作流提供基础设施。

完成第 2 月和第 3-4 月后，再补充准确率、引用命中率、自动化任务数、成本控制等指标。

## 本周复盘模板

- 我新增了哪些 AI 工程能力？
- 哪些能力来自我已有的 Java 后端经验？
- 哪些地方是 AI 应用独有的新知识？
- 下周做 RAG 时，这个网关要怎么被复用？
