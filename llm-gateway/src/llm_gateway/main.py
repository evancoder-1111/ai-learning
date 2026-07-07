"""FastAPI application layer for the LLM Gateway.

这个模块是整个服务的入口层，负责三件事：

1. 创建 FastAPI app，并把配置、Provider 客户端、限流器挂到 app.state。
2. 暴露 HTTP API，把外部请求转换为内部 Provider 调用。
3. 在网关层统一处理限流、结构化输出校验、成本统计和审计日志。

学习重点：
- 业务系统不应该直接散落调用模型厂商 API，而应该通过这种网关统一治理。
- create_app 支持依赖注入，测试时可以塞入 fake provider 和 fake limiter。
- 当前审计日志是内存版，生产环境应替换为数据库或日志系统。
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from llm_gateway.costing import estimate_cost_usd
from llm_gateway.models import AuditLogEntry, ChatRequest, ChatResponse, Usage
from llm_gateway.providers import ProviderClient, ProviderError, build_provider_clients
from llm_gateway.rate_limit import InMemoryRateLimiter
from llm_gateway.settings import GatewaySettings

logger = logging.getLogger("llm_gateway")


def create_app(
    settings: GatewaySettings | None = None,
    providers: dict[str, ProviderClient] | None = None,
    rate_limiter: InMemoryRateLimiter | None = None,
) -> FastAPI:
    """Create a configured FastAPI application.

    参数都允许外部传入，这是为了让测试和生产部署都更容易：
    - settings: 控制默认 Provider、限流、模型配置。
    - providers: 控制真实 Provider 客户端，测试时可以替换成静态返回。
    - rate_limiter: 控制限流策略，生产环境可替换成 Redis 分布式限流。
    """
    settings = settings or GatewaySettings.from_env()
    providers = providers or build_provider_clients(settings)
    rate_limiter = rate_limiter or InMemoryRateLimiter(
        max_requests=settings.per_client_rate_limit,
        window_seconds=settings.rate_limit_window_seconds,
    )

    app = FastAPI(
        title="LLM Gateway",
        version="0.1.0",
        description="Unified LLM access gateway for AI application architecture practice.",
    )
    app.state.settings = settings
    app.state.providers = providers
    app.state.rate_limiter = rate_limiter

    # 学习版使用进程内 list 保存审计日志，便于理解数据流。
    # 生产环境不要这样做：多 worker、多实例部署时内存不会共享，也不具备持久化能力。
    app.state.audit_log: list[AuditLogEntry] = []

    @app.get("/health")
    async def health() -> dict[str, Any]:
        """Health endpoint for local checks, Docker healthcheck, and load balancers."""
        return {
            "status": "ok",
            "default_provider": settings.default_provider,
            "providers": sorted(settings.providers.keys()),
        }

    @app.post("/v1/chat", response_model=ChatResponse)
    async def chat(request: Request, body: ChatRequest) -> ChatResponse:
        """Unified chat completion endpoint.

        这个接口是后续 RAG、Agent、Java 业务系统共同依赖的稳定边界。
        请求方只需要知道 provider/model/messages，不需要理解不同模型厂商的协议差异。
        """
        provider_name = body.provider or settings.default_provider
        provider_settings = settings.providers.get(provider_name)
        provider_client = providers.get(provider_name)

        if provider_settings is None or provider_client is None:
            raise HTTPException(status_code=400, detail=f"Unknown provider: {provider_name}")

        # x-client-id 是推荐的调用方标识。
        # Spring Boot、RAG 服务、Agent 服务都可以用不同 client id，便于限流和成本归因。
        client_key = _client_key(request)
        limit_key = f"{client_key}:{provider_name}"
        if not rate_limiter.allow(limit_key):
            raise HTTPException(status_code=429, detail="Request rate limit exceeded")

        # 把默认 provider/model 在网关层补齐，Provider 层只处理“已解析”的请求。
        # 这个小边界能减少每个 Provider 的重复判断。
        resolved = body.model_copy(
            update={
                "provider": provider_name,
                "model": body.model or provider_settings.default_model,
            }
        )

        try:
            provider_result = await provider_client.complete(resolved, provider_settings)
        except ProviderError as exc:
            # 外部模型服务失败统一映射为 502，表示网关可用但上游 Provider 出错。
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        # 成本计算放在网关层，而不是业务系统层。
        # 这样后续无论 RAG 或 Agent 怎么调用，都可以统一统计成本。
        usage = Usage(
            prompt_tokens=provider_result.prompt_tokens,
            completion_tokens=provider_result.completion_tokens,
            total_tokens=provider_result.prompt_tokens + provider_result.completion_tokens,
            estimated_cost_usd=estimate_cost_usd(
                provider_settings,
                provider_result.prompt_tokens,
                provider_result.completion_tokens,
            ),
        )

        parsed_json = None
        if resolved.response_format == "json_object":
            # 结构化输出是 Agent 工作流的基础。
            # 在网关层强校验，可以避免业务系统拿到“看起来像 JSON 但实际不可解析”的内容。
            parsed_json = _parse_json_response(provider_result.content)

        response = ChatResponse(
            provider=provider_name,
            model=resolved.model or provider_settings.default_model,
            content=provider_result.content,
            parsed_json=parsed_json,
            usage=usage,
        )
        _append_audit_log(app, response, resolved, client_key)
        return response

    @app.get("/v1/usage/summary")
    async def usage_summary() -> dict[str, Any]:
        """Return in-memory usage summary for demos and learning.

        注意：这是教学版统计接口。生产环境应将调用日志写入持久化存储，
        再由 ClickHouse / Elasticsearch / Prometheus 等系统做统计和展示。
        """
        entries: list[AuditLogEntry] = app.state.audit_log
        providers_summary: dict[str, dict[str, float | int]] = {}
        for entry in entries:
            provider_summary = providers_summary.setdefault(
                entry.provider,
                {"calls": 0, "total_tokens": 0, "estimated_cost_usd": 0.0},
            )
            provider_summary["calls"] += 1
            provider_summary["total_tokens"] += entry.total_tokens
            provider_summary["estimated_cost_usd"] += entry.estimated_cost_usd

        total_cost = sum(entry.estimated_cost_usd for entry in entries)
        return {
            "total_calls": len(entries),
            "total_tokens": sum(entry.total_tokens for entry in entries),
            "estimated_cost_usd": round(total_cost, 8),
            "providers": {
                provider: {
                    **summary,
                    "estimated_cost_usd": round(float(summary["estimated_cost_usd"]), 8),
                }
                for provider, summary in providers_summary.items()
            },
        }

    return app


def _parse_json_response(content: str) -> dict[str, Any] | list[Any]:
    """Parse and validate model output when response_format=json_object."""
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=502,
            detail="Provider response_format=json_object did not return valid JSON",
        ) from exc

    if not isinstance(parsed, dict | list):
        raise HTTPException(
            status_code=502,
            detail="Provider response_format=json_object must return a JSON object or array",
        )
    return parsed


def _client_key(request: Request) -> str:
    """Resolve the logical caller id used for rate limiting and audit records."""
    explicit = request.headers.get("x-client-id")
    if explicit:
        return explicit
    if request.client:
        return request.client.host
    return "unknown"


def _append_audit_log(
    app: FastAPI,
    response: ChatResponse,
    request: ChatRequest,
    client_key: str,
) -> None:
    """Append one normalized audit record after a successful model call."""
    entry = AuditLogEntry(
        id=response.id,
        created_at=datetime.now(UTC),
        provider=response.provider,
        model=response.model,
        response_format=request.response_format,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        total_tokens=response.usage.total_tokens,
        estimated_cost_usd=response.usage.estimated_cost_usd,
        client_key=client_key,
    )
    app.state.audit_log.append(entry)

    # extra 字段交给日志系统处理；生产环境可加 trace_id、tenant_id、scenario 等字段。
    logger.info(
        "llm_gateway_call",
        extra={
            "provider": entry.provider,
            "model": entry.model,
            "total_tokens": entry.total_tokens,
            "estimated_cost_usd": entry.estimated_cost_usd,
        },
    )


# Uvicorn/FastAPI CLI 会通过 "llm_gateway.main:app" 找到这个对象。
# 测试代码则优先调用 create_app(...)，以便注入假 Provider。
app = create_app()
