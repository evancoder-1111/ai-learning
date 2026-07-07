import pytest
from httpx import ASGITransport, AsyncClient

from llm_gateway.main import create_app
from llm_gateway.models import ChatRequest, ProviderResult
from llm_gateway.rate_limit import InMemoryRateLimiter
from llm_gateway.settings import GatewaySettings, ProviderSettings


class StaticProvider:
    def __init__(self, content: str = "hello"):
        self.content = content
        self.calls = 0

    async def complete(
        self,
        request: ChatRequest,
        provider_settings: ProviderSettings,
    ) -> ProviderResult:
        self.calls += 1
        return ProviderResult(
            content=self.content,
            prompt_tokens=100,
            completion_tokens=50,
            raw={"provider": provider_settings.name},
        )


def make_settings() -> GatewaySettings:
    return GatewaySettings(
        default_provider="mock",
        providers={
            "mock": ProviderSettings(
                name="mock",
                type="mock",
                default_model="demo-model",
                input_token_usd_per_1k=0.01,
                output_token_usd_per_1k=0.02,
            )
        },
    )


@pytest.fixture
def anyio_backend():
    return "asyncio"


def make_transport(
    provider: StaticProvider | None = None,
    rate_limiter: InMemoryRateLimiter | None = None,
) -> ASGITransport:
    app = create_app(
        settings=make_settings(),
        providers={"mock": provider or StaticProvider()},
        rate_limiter=rate_limiter or InMemoryRateLimiter(max_requests=20, window_seconds=60),
    )
    return ASGITransport(app=app)


@pytest.mark.anyio
async def test_chat_returns_provider_content_and_cost_estimate():
    async with AsyncClient(
        transport=make_transport(StaticProvider("architecture-ready")),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/v1/chat",
            json={
                "messages": [{"role": "user", "content": "hello"}],
                "provider": "mock",
                "model": "demo-model",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "mock"
    assert body["model"] == "demo-model"
    assert body["content"] == "architecture-ready"
    assert body["usage"]["prompt_tokens"] == 100
    assert body["usage"]["completion_tokens"] == 50
    assert body["usage"]["total_tokens"] == 150
    assert body["usage"]["estimated_cost_usd"] == pytest.approx(0.002)


@pytest.mark.anyio
async def test_chat_can_return_structured_json():
    async with AsyncClient(
        transport=make_transport(StaticProvider('{"risk": "low", "next_step": "ship"}')),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/v1/chat",
            json={
                "messages": [{"role": "user", "content": "return json"}],
                "provider": "mock",
                "response_format": "json_object",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["parsed_json"] == {"risk": "low", "next_step": "ship"}


@pytest.mark.anyio
async def test_invalid_structured_json_returns_bad_gateway():
    async with AsyncClient(
        transport=make_transport(StaticProvider("not-json")),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/v1/chat",
            json={
                "messages": [{"role": "user", "content": "return json"}],
                "provider": "mock",
                "response_format": "json_object",
            },
        )

    assert response.status_code == 502
    assert "valid JSON" in response.json()["detail"]


@pytest.mark.anyio
async def test_rate_limit_is_enforced_per_provider_and_client():
    payload = {"messages": [{"role": "user", "content": "ping"}], "provider": "mock"}
    async with AsyncClient(
        transport=make_transport(
            StaticProvider("ok"),
            InMemoryRateLimiter(max_requests=2, window_seconds=60),
        ),
        base_url="http://test",
    ) as client:
        assert (await client.post("/v1/chat", json=payload)).status_code == 200
        assert (await client.post("/v1/chat", json=payload)).status_code == 200
        limited = await client.post("/v1/chat", json=payload)

    assert limited.status_code == 429
    assert "rate limit" in limited.json()["detail"].lower()


@pytest.mark.anyio
async def test_usage_summary_aggregates_logged_calls():
    payload = {"messages": [{"role": "user", "content": "ping"}], "provider": "mock"}
    async with AsyncClient(
        transport=make_transport(StaticProvider("ok")),
        base_url="http://test",
    ) as client:
        await client.post("/v1/chat", json=payload)
        await client.post("/v1/chat", json=payload)
        summary = await client.get("/v1/usage/summary")

    assert summary.status_code == 200
    body = summary.json()
    assert body["total_calls"] == 2
    assert body["total_tokens"] == 300
    assert body["estimated_cost_usd"] == pytest.approx(0.004)
    assert body["providers"]["mock"]["calls"] == 2


def test_default_settings_include_two_real_provider_types():
    settings = GatewaySettings.default()

    assert "openai" in settings.providers
    assert "ollama" in settings.providers
    assert settings.providers["openai"].type == "openai_compatible"
    assert settings.providers["ollama"].type == "ollama"


@pytest.mark.anyio
async def test_default_mock_provider_supports_structured_json_mode():
    app = create_app(settings=GatewaySettings.default())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/v1/chat",
            json={
                "provider": "mock",
                "response_format": "json_object",
                "messages": [{"role": "user", "content": "返回一个学习建议"}],
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["parsed_json"]["provider"] == "mock"
    assert body["parsed_json"]["message"] == "返回一个学习建议"
