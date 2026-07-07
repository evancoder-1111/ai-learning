# LLM Gateway 部署手册

本文档用于把 `llm-gateway` 从本地学习 Demo 部署成一个可被 Java / Spring Boot / 前端调用的 AI 基础服务。当前版本定位是学习和作品集演示，默认使用内存限流与内存审计日志；如果要进入生产环境，需要按本文档的“生产化改造清单”继续增强。

## 1. 服务说明

`llm-gateway` 是统一大模型调用网关，负责把不同模型 Provider 的调用差异收敛到一组稳定 HTTP API。

核心职责：

- 统一入口：业务系统只调用 `/v1/chat`，不直接绑定具体模型厂商。
- 多 Provider：内置 `mock`、`openai_compatible`、`ollama` 三类 Provider。
- 结构化输出：支持 `response_format=json_object`，并在网关层校验模型返回值是否为合法 JSON。
- 成本统计：按 prompt token 和 completion token 估算调用成本。
- 限流保护：按客户端和 Provider 维度做内存限流。
- 审计日志：记录每次调用的 Provider、模型、token、成本和客户端标识。

关键接口：

| 接口 | 方法 | 说明 |
| --- | --- | --- |
| `/health` | GET | 健康检查，返回默认 Provider 和可用 Provider 列表 |
| `/docs` | GET | FastAPI 自动生成的 Swagger 文档 |
| `/v1/chat` | POST | 统一 LLM 聊天调用接口 |
| `/v1/usage/summary` | GET | 当前进程内调用次数、token 和成本汇总 |

## 2. 目录结构

```text
ai-transition-workbench/
  docs/
    deployment-guide.md
    learning-roadmap.md
    portfolio-checklist.md
    week-01-java-manager-to-ai-engineering.md
  llm-gateway/
    Dockerfile
    docker-compose.yml
    pyproject.toml
    README.md
    .env.example
    src/llm_gateway/
      main.py
      providers.py
      settings.py
      models.py
      rate_limit.py
      costing.py
    tests/
      test_gateway.py
```

## 3. 前置条件

本地运行需要：

- Python 3.11+，当前已用 Python 3.12 验证。
- PowerShell。
- 可选：Docker Desktop，用于容器部署。
- 可选：Ollama，用于本地模型调用。
- 可选：OpenAI-compatible API Key，用于调用云端模型。

当前工作区已经创建了虚拟环境：

```powershell
C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv
```

如果换机器部署，需要重新创建虚拟环境：

```powershell
cd C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .\llm-gateway[dev]
```

## 4. 本地开发部署

进入服务目录：

```powershell
cd C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\llm-gateway
```

启动开发服务：

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --reload --host 127.0.0.1 --port 8000
```

访问：

- Swagger 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health

健康检查应返回类似：

```json
{
  "status": "ok",
  "default_provider": "mock",
  "providers": ["mock", "ollama", "openai"]
}
```

Windows 中文路径注意事项：

- PowerShell 对中文源码或 JSON 字符串的编码有时会被终端配置影响。
- 如果请求体包含中文，建议通过对象转 JSON，并用 UTF-8 字节发送。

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

## 5. 环境变量配置

可以复制示例配置：

```powershell
Copy-Item .env.example .env
```

当前代码不会自动读取 `.env` 文件；本地开发时可以直接在 PowerShell 设置环境变量，Docker Compose 会读取当前 shell 环境变量。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LLM_GATEWAY_DEFAULT_PROVIDER` | `mock` | 默认 Provider，可选 `mock`、`openai`、`ollama` |
| `LLM_GATEWAY_RATE_LIMIT` | `60` | 每个客户端在窗口期内允许请求次数 |
| `LLM_GATEWAY_RATE_WINDOW_SECONDS` | `60` | 限流窗口秒数 |
| `OPENAI_API_KEY` | 空 | OpenAI-compatible Provider 使用的 API Key |
| `LLM_GATEWAY_PROVIDERS_JSON` | 空 | 完整覆盖 Provider 配置的 JSON 字符串 |

### 5.1 使用 mock Provider

mock Provider 不访问外部网络，适合接口联调、测试和演示：

```powershell
$env:LLM_GATEWAY_DEFAULT_PROVIDER="mock"
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --host 127.0.0.1 --port 8000
```

### 5.2 使用 OpenAI-compatible Provider

适用于 OpenAI 或兼容 `/v1/chat/completions` 协议的模型服务。

```powershell
$env:OPENAI_API_KEY="replace-with-your-real-key"
$env:LLM_GATEWAY_DEFAULT_PROVIDER="openai"
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --host 127.0.0.1 --port 8000
```

安全要求：

- 不要把真实 API Key 写入代码、Markdown 或 Git 仓库。
- 不要把 `.env` 提交到仓库，当前 `.gitignore` 已忽略 `.env`。
- 给团队演示时使用最小权限、可随时撤销的 Key。

### 5.3 使用 Ollama Provider

先确认 Ollama 已启动，并且本地能访问：

```powershell
Invoke-RestMethod -Uri http://localhost:11434/api/tags -Method Get
```

启动网关：

```powershell
$env:LLM_GATEWAY_DEFAULT_PROVIDER="ollama"
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --host 127.0.0.1 --port 8000
```

如果在 Docker 容器中访问宿主机 Ollama，Provider 的 `base_url` 通常要改成：

```text
http://host.docker.internal:11434
```

可以通过 `LLM_GATEWAY_PROVIDERS_JSON` 覆盖：

```powershell
$env:LLM_GATEWAY_PROVIDERS_JSON='{"ollama":{"type":"ollama","default_model":"qwen3:8b","base_url":"http://host.docker.internal:11434"}}'
```

## 6. Docker Compose 部署

进入目录：

```powershell
cd C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\llm-gateway
```

构建并启动：

```powershell
docker compose up --build
```

后台启动：

```powershell
docker compose up --build -d
```

查看日志：

```powershell
docker compose logs -f llm-gateway
```

检查健康状态：

```powershell
docker compose ps
Invoke-RestMethod -Uri http://127.0.0.1:8000/health -Method Get
```

停止服务：

```powershell
docker compose down
```

## 7. 手工生产部署参考

生产环境不建议使用 `--reload`。可使用：

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m uvicorn llm_gateway.main:app --host 0.0.0.0 --port 8000 --workers 2
```

建议部署形态：

```text
业务系统 / Spring Boot
  -> Nginx / API Gateway
  -> LLM Gateway
  -> OpenAI-compatible / Ollama / 私有模型服务
```

Nginx 反向代理示例：

```nginx
server {
    listen 80;
    server_name llm-gateway.example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

企业内网部署建议：

- 只在内网暴露服务，不直接暴露公网。
- 通过 API Gateway 加认证、鉴权、IP 白名单和审计。
- 对 `/docs` 做访问控制，避免暴露接口说明。
- 对模型返回内容做日志脱敏，避免记录敏感业务数据。

## 8. 接口调用示例

普通文本：

```powershell
$payload = @{
  provider = 'mock'
  messages = @(
    @{ role = 'system'; content = '你是企业AI助手' },
    @{ role = 'user'; content = '说明RAG系统的部署步骤' }
  )
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/v1/chat `
  -Method Post `
  -Headers @{ 'x-client-id' = 'spring-boot-demo' } `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
```

结构化 JSON：

```powershell
$payload = @{
  provider = 'mock'
  response_format = 'json_object'
  messages = @(@{ role = 'user'; content = '输出一个项目风险评估JSON' })
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/v1/chat `
  -Method Post `
  -Headers @{ 'x-client-id' = 'risk-demo' } `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
```

用量汇总：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/v1/usage/summary -Method Get
```

## 9. Java / Spring Boot 接入

建议 Spring Boot 侧把网关地址配置为环境变量或配置中心参数：

```yaml
ai:
  llm-gateway:
    base-url: http://127.0.0.1:8000
```

WebClient 示例：

```java
record ChatMessage(String role, String content) {}
record ChatRequest(String provider, String model, List<ChatMessage> messages) {}

WebClient client = WebClient.builder()
    .baseUrl("http://127.0.0.1:8000")
    .defaultHeader("x-client-id", "spring-boot-demo")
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

生产建议：

- 设置连接超时、读取超时和重试策略。
- 对 429 做退避重试或降级。
- 对 502 做错误提示和人工兜底。
- 业务系统不要直接记录完整 prompt，必要时做脱敏。

## 10. 验证清单

部署完成后逐项检查：

- `GET /health` 返回 `status=ok`。
- `GET /docs` 能打开 Swagger 文档。
- `POST /v1/chat` 使用 `mock` 返回 200。
- `POST /v1/chat` 使用真实 Provider 时，API Key 或 Ollama 服务可用。
- `GET /v1/usage/summary` 能看到调用次数增加。
- 限流生效：连续超过 `LLM_GATEWAY_RATE_LIMIT` 后返回 429。
- 日志没有输出 API Key、密码或敏感业务数据。

## 11. 排障

### 11.1 端口被占用

查看 8000 端口：

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess
```

停止进程：

```powershell
Stop-Process -Id <PID>
```

### 11.2 找不到模块 `llm_gateway`

确认已经安装项目：

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m pip install -e .\llm-gateway[dev]
```

或者确认当前目录是：

```powershell
C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\llm-gateway
```

### 11.3 OpenAI-compatible Provider 返回 502

常见原因：

- `OPENAI_API_KEY` 未设置。
- `base_url` 不兼容 `/chat/completions` 协议。
- 模型名错误。
- 网络无法访问模型服务。
- 供应商返回格式不包含 `choices[0].message.content`。

### 11.4 Ollama Provider 返回 502

常见原因：

- Ollama 未启动。
- 模型未下载。
- 容器内访问宿主机时仍使用了 `localhost:11434`。
- Ollama 响应格式不包含 `message.content`。

### 11.5 中文乱码

优先使用 UTF-8 字节发送请求体：

```powershell
-ContentType 'application/json; charset=utf-8' `
-Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
```

如果是终端显示乱码，先用浏览器打开 `/docs` 测试，或用 Python/httpx 直接发送请求。

## 12. 生产化改造清单

当前版本适合学习、演示和作品集。进入企业生产前，建议补齐：

- 认证鉴权：API Key、JWT 或接入企业网关。
- 分布式限流：Redis、网关限流或服务网格限流。
- 持久化审计：PostgreSQL / ClickHouse / Elasticsearch。
- 日志脱敏：隐藏手机号、身份证、客户名称、密钥和内部地址。
- Prompt 安全：Prompt Injection 检测、工具调用白名单、输出过滤。
- 观测指标：Prometheus metrics、trace_id、Provider 延迟分布。
- 模型路由：按场景、成本、延迟、可用性选择模型。
- 降级策略：模型不可用时返回缓存答案、人工处理或低成本模型。
- 配置管理：配置中心或 K8s Secret，不用纯环境变量传复杂 JSON。
- 测试覆盖：真实 Provider 合约测试、压测、限流测试、异常注入测试。

## 13. 升级与回滚

升级前：

```powershell
& 'C:\Users\evanc\Desktop\玩ai\codex\ai-transition-workbench\.venv\Scripts\python.exe' -m pytest
```

Docker 部署升级：

```powershell
docker compose build --no-cache
docker compose up -d
docker compose logs -f llm-gateway
```

回滚方式：

- 保留上一版镜像标签。
- 保留上一版 `.env` 和 Provider 配置。
- 升级失败时恢复旧镜像和旧配置，再执行 `docker compose up -d`。

## 14. 和后续 RAG / Agent 的关系

后续第 2 月 RAG 和第 3-4 月 Agent 都应复用这个网关：

- RAG 服务不直接调用模型，而是调用 `llm-gateway`。
- Agent 工具执行前后都通过 `x-client-id` 标记调用来源。
- 评测脚本通过 `/v1/usage/summary` 观察成本。
- 后续可以把 `metadata` 字段扩展为 trace_id、tenant_id、scenario 等治理信息。
