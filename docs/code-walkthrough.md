# LLM Gateway 代码阅读指南

这份文档配合源码注释阅读。建议阅读顺序是：接口契约 -> 配置 -> Provider -> API 入口 -> 测试。

## 1. 总体调用链

```text
业务系统 / Swagger / 测试
  -> POST /v1/chat
  -> main.py 解析 provider/model/client_id
  -> rate_limit.py 判断是否超限
  -> providers.py 调用 mock/openai/ollama
  -> costing.py 估算成本
  -> main.py 写入审计日志
  -> ChatResponse 返回调用方
```

## 2. 文件职责

| 文件 | 职责 | 学习重点 |
| --- | --- | --- |
| `models.py` | 定义请求、响应、Provider 标准结果、审计记录 | API 契约稳定性 |
| `settings.py` | 定义 Provider 和网关配置 | 配置驱动架构 |
| `providers.py` | 封装不同模型供应商协议 | 适配器模式 |
| `main.py` | FastAPI 入口、路由、限流、审计、成本统计 | 网关治理逻辑 |
| `rate_limit.py` | 内存限流 | 保护模型服务和控制成本 |
| `costing.py` | token 成本估算 | AI 应用的成本意识 |
| `tests/test_gateway.py` | 行为测试 | 用测试描述网关能力 |

## 3. 为什么要有 Provider 抽象

如果业务系统直接调用模型供应商 API，会产生几个问题：

- 每个系统都要自己处理 API Key、base_url、错误格式和 usage 字段。
- 后续换模型时影响面大。
- 成本统计和日志审计散落在各业务系统里。
- RAG 和 Agent 会重复造调用模型的轮子。

`ProviderClient` 协议把差异收敛为一个方法：

```python
async def complete(
    request: ChatRequest,
    provider_settings: ProviderSettings,
) -> ProviderResult:
    ...
```

只要新 Provider 返回 `ProviderResult`，网关层就能继续复用限流、成本统计和审计逻辑。

## 4. `/v1/chat` 为什么这样设计

`ChatRequest` 只保留最小必要字段：

- `messages`: 对话上下文。
- `provider`: 指定供应商，不传则用默认值。
- `model`: 指定模型，不传则用 Provider 默认模型。
- `response_format`: 普通文本或结构化 JSON。
- `max_tokens`、`temperature`: 最常见的生成控制参数。
- `metadata`: 预留治理字段。

这样设计的好处：

- 第一阶段足够简单，容易跑通。
- 第二阶段 RAG 可以直接复用。
- 第三阶段 Agent 可以把工具调用、trace_id、审批信息逐步放进 `metadata`。

## 5. 为什么要在网关层校验 JSON

Agent 和自动化工作流通常要求模型返回结构化 JSON。如果只在 prompt 里说“请返回 JSON”，模型仍可能返回解释性文字、Markdown 或半截 JSON。

网关层在 `response_format=json_object` 时调用 `_parse_json_response`：

- 合法 JSON：填充 `parsed_json`。
- 非法 JSON：返回 502。

这样业务系统拿到的结果更可靠，也能更早发现模型输出不稳定的问题。

## 6. 当前学习版和生产版的差异

当前学习版：

- 审计日志在内存里。
- 限流在内存里。
- Provider 配置主要来自环境变量。
- 成本价格写在默认配置里。
- 没有鉴权。

生产版建议：

- 审计日志写入 ClickHouse、PostgreSQL 或 Elasticsearch。
- 限流迁移到 Redis、API Gateway 或服务网格。
- API Key 放到 Secret 管理系统。
- `/docs`、`/v1/usage/summary` 加访问控制。
- 增加 trace_id、tenant_id、user_id 和场景字段。
- 对 prompt、响应和日志做敏感信息脱敏。

## 7. 新增一个 Provider 的步骤

1. 在 `ProviderSettings.type` 的 `Literal` 里增加类型，例如 `"zhipu"`。
2. 在 `providers.py` 新建 `ZhipuProvider`，实现 `complete`。
3. 把供应商响应转换成 `ProviderResult`。
4. 在 `build_provider_clients` 增加映射。
5. 在测试中补一个静态 Provider 或合约测试。
6. 在部署文档中补环境变量和调用示例。

## 8. 后续和 RAG / Agent 的扩展点

RAG 阶段：

- 文档检索服务调用 `/v1/chat` 生成最终答案。
- `metadata` 增加 `knowledge_base_id`、`document_ids`、`trace_id`。
- usage 汇总可以评估每次问答成本。

Agent 阶段：

- Agent 编排器调用 `/v1/chat` 做规划、工具选择和结果总结。
- `response_format=json_object` 用于工具调用参数生成。
- 审计日志记录每次 Agent 子步骤的模型成本。

LLMOps 阶段：

- Provider 增加模型路由。
- 根据失败率、延迟、成本动态选择模型。
- 将调用日志接入监控系统。
