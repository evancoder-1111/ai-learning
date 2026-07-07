"""Configuration models for the LLM Gateway.

配置层的目标是让“模型供应商差异”尽量通过配置解决，而不是散落在业务代码里。

当前配置来源：
- GatewaySettings.default(): 内置学习默认值。
- GatewaySettings.from_env(): 从环境变量覆盖默认值。

生产环境可以继续扩展为：
- 从 YAML/JSON 配置文件加载。
- 从配置中心加载。
- 从 Kubernetes Secret / Vault 加载敏感信息。
"""

from __future__ import annotations

import json
import os
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ProviderSettings(BaseModel):
    """One upstream model provider configuration."""

    name: str
    type: Literal["mock", "openai_compatible", "ollama"]
    default_model: str
    base_url: str | None = None

    # 存环境变量名，而不是直接存密钥。这样配置可以提交，真实密钥留在部署环境里。
    api_key_env: str | None = None

    # 单价按每 1000 token 估算。学习版用于成本意识训练，生产环境应按供应商最新价格维护。
    input_token_usd_per_1k: float = Field(default=0, ge=0)
    output_token_usd_per_1k: float = Field(default=0, ge=0)
    timeout_seconds: float = Field(default=30, gt=0)


class GatewaySettings(BaseModel):
    """Runtime settings for the whole gateway service."""

    service_name: str = "llm-gateway"
    default_provider: str = "mock"
    per_client_rate_limit: int = Field(default=60, gt=0)
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    providers: dict[str, ProviderSettings]

    @model_validator(mode="after")
    def provider_keys_match_names(self) -> "GatewaySettings":
        """Fail fast when provider config is inconsistent."""
        for key, provider in self.providers.items():
            if provider.name != key:
                raise ValueError(f"Provider key '{key}' must match provider name '{provider.name}'")
        if self.default_provider not in self.providers:
            raise ValueError(f"Default provider '{self.default_provider}' is not configured")
        return self

    @classmethod
    def default(cls) -> "GatewaySettings":
        """Return safe defaults for local learning.

        mock 是默认 Provider，所以项目第一次启动不需要外部服务和 API Key。
        openai/ollama 也预置好，后续只需要切换默认 Provider 或显式传 provider。
        """
        return cls(
            providers={
                "mock": ProviderSettings(
                    name="mock",
                    type="mock",
                    default_model="mock-echo",
                ),
                "openai": ProviderSettings(
                    name="openai",
                    type="openai_compatible",
                    default_model="gpt-4.1-mini",
                    base_url="https://api.openai.com/v1",
                    api_key_env="OPENAI_API_KEY",
                    input_token_usd_per_1k=0.0004,
                    output_token_usd_per_1k=0.0016,
                ),
                "ollama": ProviderSettings(
                    name="ollama",
                    type="ollama",
                    default_model="qwen3:8b",
                    base_url="http://localhost:11434",
                ),
            }
        )

    @classmethod
    def from_env(cls) -> "GatewaySettings":
        """Load settings from environment variables.

        这不是完整配置中心，只是第一阶段最轻量的部署方式。
        复杂 Provider 配置可以通过 LLM_GATEWAY_PROVIDERS_JSON 一次性覆盖。
        """
        settings = cls.default()
        providers_json = os.getenv("LLM_GATEWAY_PROVIDERS_JSON")
        if providers_json:
            # JSON 的 key 是 provider 名称；value 里不需要重复写 name。
            raw_providers = json.loads(providers_json)
            providers = {
                key: ProviderSettings(name=key, **value)
                for key, value in raw_providers.items()
            }
            settings = settings.model_copy(update={"providers": providers})

        default_provider = os.getenv("LLM_GATEWAY_DEFAULT_PROVIDER")
        if default_provider:
            settings = settings.model_copy(update={"default_provider": default_provider})

        # 环境变量天然是字符串，所以这里做显式 int 转换，让配置错误尽早暴露。
        rate_limit = os.getenv("LLM_GATEWAY_RATE_LIMIT")
        if rate_limit:
            settings = settings.model_copy(update={"per_client_rate_limit": int(rate_limit)})

        window_seconds = os.getenv("LLM_GATEWAY_RATE_WINDOW_SECONDS")
        if window_seconds:
            settings = settings.model_copy(update={"rate_limit_window_seconds": int(window_seconds)})

        return cls.model_validate(settings.model_dump())
