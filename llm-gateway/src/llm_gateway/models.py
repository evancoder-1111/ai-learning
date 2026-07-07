"""Pydantic request/response models used by the public API and providers.

这些模型是网关最重要的“接口契约”：
- ChatRequest 是业务系统发进来的标准请求。
- ProviderResult 是各 Provider 返回给网关层的标准结果。
- ChatResponse 是网关返回给业务系统的标准响应。

只要这些模型保持稳定，后续新增 Provider、RAG、Agent 时就不会影响调用方。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Single chat message compatible with common LLM chat APIs."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    """Unified chat request accepted by /v1/chat."""

    # messages 至少一条，避免空请求打到模型服务。
    messages: list[ChatMessage] = Field(min_length=1)

    # provider/model 都可选；为空时由网关配置补默认值。
    provider: str | None = None
    model: str | None = None

    # json_object 是 Agent/RAG 常见模式；网关会校验返回内容能否被 JSON 解析。
    response_format: Literal["text", "json_object"] = "text"

    # max_tokens/temperature 是最小必要参数，后续可扩展 top_p、stop、tools 等。
    max_tokens: int | None = Field(default=None, gt=0)
    temperature: float = Field(default=0.2, ge=0, le=2)

    # metadata 预留给 trace_id、tenant_id、scenario 等治理字段。
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderResult(BaseModel):
    """Normalized result returned by a Provider adapter."""

    content: str

    # token 由真实 Provider 返回；mock 会做粗略估算。
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)

    # raw 保留上游原始响应，方便排障；生产日志里不要直接记录敏感内容。
    raw: dict[str, Any] = Field(default_factory=dict)


class Usage(BaseModel):
    """Usage and cost estimate returned to callers."""

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)


class ChatResponse(BaseModel):
    """Public response returned by /v1/chat."""

    # 使用类似 chatcmpl_xxx 的格式，便于后续和 OpenAI-compatible 调用日志对齐。
    id: str = Field(default_factory=lambda: f"chatcmpl_{uuid4().hex}")
    provider: str
    model: str
    content: str

    # 只有 response_format=json_object 时才会填充。
    parsed_json: dict[str, Any] | list[Any] | None = None
    usage: Usage


class AuditLogEntry(BaseModel):
    """Internal audit record for one successful model call."""

    id: str
    created_at: datetime
    provider: str
    model: str
    response_format: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    client_key: str
