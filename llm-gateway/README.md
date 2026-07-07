# LLM Gateway

统一 LLM 调用网关，用于第一阶段 AI 工程基础训练。

## 能力

- FastAPI HTTP 服务，可被 Java / Spring Boot / 前端直接调用。
- Provider 抽象：`mock`、`openai_compatible`、`ollama`。
- 结构化 JSON 输出校验：`response_format=json_object`。
- 内存限流：按客户端和 Provider 维度限制请求。
- 调用日志和用量统计：token、调用次数、估算成本。
- pytest 行为测试。

## 文档入口

- 完整部署手册：`..\docs\deployment-guide.md`
- 代码阅读指南：`..\docs\code-walkthrough.md`
- 6 个月学习路线：`..\docs\learning-roadmap.md`
- 第一周学习笔记：`..\docs\week-01-java-manager-to-ai-engineering.md`

## 本地运行

```powershell
cd C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\llm-gateway
..\.venv\Scripts\python.exe -m uvicorn llm_gateway.main:app --reload --port 8000
```

如果 PowerShell 不接受上面的相对路径，使用下面的绝对路径：

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --reload --port 8000
```

## 测试

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m pytest
```

## 调用示例

```powershell
$payload = @{
  provider = 'mock'
  messages = @(@{ role = 'user'; content = '给我一个RAG学习计划' })
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/v1/chat `
  -Method Post `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
```

结构化 JSON：

```powershell
$payload = @{
  provider = 'mock'
  response_format = 'json_object'
  messages = @(@{ role = 'user'; content = '返回JSON' })
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/v1/chat `
  -Method Post `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
```

## Spring Boot 调用示例

```java
record ChatMessage(String role, String content) {}
record ChatRequest(String provider, String model, List<ChatMessage> messages) {}

WebClient client = WebClient.builder()
    .baseUrl("http://127.0.0.1:8000")
    .build();

Map response = client.post()
    .uri("/v1/chat")
    .bodyValue(new ChatRequest(
        "mock",
        "mock-echo",
        List.of(new ChatMessage("user", "hello"))
    ))
    .retrieve()
    .bodyToMono(Map.class)
    .block();
```

## Docker

```powershell
docker compose up --build
```

## 接入真实 Provider

OpenAI-compatible：

```powershell
$env:OPENAI_API_KEY="replace-with-your-key"
$env:LLM_GATEWAY_DEFAULT_PROVIDER="openai"
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --port 8000
```

Ollama：

```powershell
$env:LLM_GATEWAY_DEFAULT_PROVIDER="ollama"
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --port 8000
```
