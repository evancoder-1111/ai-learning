"""Provider adapter layer.

这个模块负责把不同模型服务的协议差异封装起来。

设计原则：
- API 层只依赖 ProviderClient 协议，不关心具体厂商。
- 每个 Provider 只负责“怎么请求上游”和“怎么把上游响应标准化”。
- 所有 Provider 都返回 ProviderResult，便于网关层统一计算成本、记录审计。

后续扩展：
- 接入通义、智谱、Kimi、Minimax 等兼容 OpenAI 协议的服务时，优先复用
  OpenAICompatibleProvider，并通过 base_url/model/api_key_env 配置差异。
- 如果供应商协议完全不同，再新增一个 Provider 类。
"""

from __future__ import annotations

import json
import os
from typing import Protocol

import httpx

from llm_gateway.models import ChatRequest, ProviderResult
from llm_gateway.settings import GatewaySettings, ProviderSettings


class ProviderError(RuntimeError):
    """Normalized upstream provider failure.

    Provider 层把 httpx、响应格式、认证缺失等错误统一包成 ProviderError。
    API 层再把它映射成 HTTP 502，调用方就不用理解每个厂商的异常类型。
    """

    pass


class ProviderClient(Protocol):
    """Minimal interface every provider adapter must implement."""

    async def complete(
        self,
        request: ChatRequest,
        provider_settings: ProviderSettings,
    ) -> ProviderResult:
        ...


class MockProvider:
    """Local provider used for tests, demos, and offline learning.

    mock 不访问外部模型服务，所以非常适合第一周学习：
    - 可以先把 API、限流、审计、成本统计跑通。
    - 可以在没有 API Key、没有 Ollama 的情况下验证业务链路。
    """

    async def complete(
        self,
        request: ChatRequest,
        provider_settings: ProviderSettings,
    ) -> ProviderResult:
        # 用最后一条 user 消息模拟模型回答；真实 Provider 会把完整 messages 发给模型。
        latest_user_message = next(
            (message.content for message in reversed(request.messages) if message.role == "user"),
            "",
        )

        # response_format=json_object 时，mock 也返回合法 JSON，便于本地测试 Agent/RAG
        # 的结构化输出链路。
        if request.response_format == "json_object":
            content = json.dumps(
                {
                    "provider": provider_settings.name,
                    "model": request.model or provider_settings.default_model,
                    "message": latest_user_message,
                },
                ensure_ascii=False,
            )
        else:
            content = f"[mock:{request.model or provider_settings.default_model}] {latest_user_message}"

        # 这里是粗略估算 token，只用于本地学习。真实 Provider 应使用上游返回的 usage。
        prompt_tokens = sum(max(1, len(message.content) // 4) for message in request.messages)
        completion_tokens = max(1, len(content) // 4)
        return ProviderResult(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw={"mock": True},
        )


class OpenAICompatibleProvider:
    """Adapter for providers compatible with /v1/chat/completions."""

    async def complete(
        self,
        request: ChatRequest,
        provider_settings: ProviderSettings,
    ) -> ProviderResult:
        if not provider_settings.base_url:
            raise ProviderError("OpenAI-compatible provider requires base_url")

        headers = {"Content-Type": "application/json"}
        if provider_settings.api_key_env:
            # 只存环境变量名，不在配置里保存真实 Key，避免密钥进入代码仓库。
            api_key = os.getenv(provider_settings.api_key_env)
            if not api_key:
                raise ProviderError(f"Missing API key env var: {provider_settings.api_key_env}")
            headers["Authorization"] = f"Bearer {api_key}"

        # OpenAI-compatible 协议的核心字段。不同供应商如果字段兼容，就可以共用此适配器。
        payload = {
            "model": request.model or provider_settings.default_model,
            "messages": [message.model_dump() for message in request.messages],
            "temperature": request.temperature,
        }
        if request.max_tokens:
            payload["max_tokens"] = request.max_tokens
        if request.response_format == "json_object":
            payload["response_format"] = {"type": "json_object"}

        # 统一从 base_url 拼接 chat/completions，部署时只需要配置供应商 base_url。
        data = await self._post_json(
            f"{provider_settings.base_url.rstrip('/')}/chat/completions",
            headers,
            payload,
            provider_settings.timeout_seconds,
        )
        try:
            # 标准 OpenAI-compatible 响应位置。
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("OpenAI-compatible response did not include choices[0].message.content") from exc

        # usage 字段不同供应商可能缺失，所以这里允许默认为 0。
        # 真实生产中可以增加 Provider 合约测试，确保成本统计准确。
        usage = data.get("usage") or {}
        return ProviderResult(
            content=content,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            raw=data,
        )

    async def _post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict,
        timeout_seconds: float,
    ) -> dict:
        """Post JSON to the upstream provider and normalize httpx failures."""
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise ProviderError(str(exc)) from exc


class OllamaProvider:
    """Adapter for local Ollama /api/chat service."""

    async def complete(
        self,
        request: ChatRequest,
        provider_settings: ProviderSettings,
    ) -> ProviderResult:
        if not provider_settings.base_url:
            raise ProviderError("Ollama provider requires base_url")

        # Ollama 的 /api/chat 协议和 OpenAI-compatible 不完全一样：
        # - stream=false 表示一次性返回，便于网关统一处理。
        # - options 里传 temperature 和 num_predict。
        payload = {
            "model": request.model or provider_settings.default_model,
            "messages": [message.model_dump() for message in request.messages],
            "stream": False,
            "options": {"temperature": request.temperature},
        }
        if request.max_tokens:
            payload["options"]["num_predict"] = request.max_tokens

        try:
            async with httpx.AsyncClient(timeout=provider_settings.timeout_seconds) as client:
                response = await client.post(
                    f"{provider_settings.base_url.rstrip('/')}/api/chat",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise ProviderError(str(exc)) from exc

        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str):
            raise ProviderError("Ollama response did not include message.content")

        # Ollama 返回 prompt_eval_count/eval_count，可近似映射为 prompt/completion token。
        return ProviderResult(
            content=content,
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=int(data.get("eval_count") or 0),
            raw=data,
        )


def build_provider_clients(settings: GatewaySettings) -> dict[str, ProviderClient]:
    """Build provider clients declared in GatewaySettings.

    新增 Provider 时，通常需要三步：
    1. 在 ProviderSettings.type 的 Literal 中增加类型。
    2. 新增 Provider 类，实现 ProviderClient.complete。
    3. 在这里把配置类型映射到 Provider 实例。
    """
    clients: dict[str, ProviderClient] = {}
    for name, provider_settings in settings.providers.items():
        if provider_settings.type == "mock":
            clients[name] = MockProvider()
        elif provider_settings.type == "openai_compatible":
            clients[name] = OpenAICompatibleProvider()
        elif provider_settings.type == "ollama":
            clients[name] = OllamaProvider()
        else:
            raise ValueError(f"Unsupported provider type: {provider_settings.type}")
    return clients
