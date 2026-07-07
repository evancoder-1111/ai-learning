"""Cost estimation helpers.

成本统计是 AI 应用架构里必须前置考虑的能力：
- RAG 一次用户问题可能触发多次模型调用。
- Agent 一次任务可能调用模型、工具、评测多轮。
- 技术经理需要能解释“功能效果”和“运行成本”的平衡。

当前只做单次调用估算，价格来自 ProviderSettings。
生产环境应按模型、区域、缓存命中、批量折扣等维度维护更精确的计费规则。
"""

from __future__ import annotations

from llm_gateway.settings import ProviderSettings


def estimate_cost_usd(
    provider_settings: ProviderSettings,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Estimate USD cost from token counts and configured per-1k prices."""
    prompt_cost = prompt_tokens / 1000 * provider_settings.input_token_usd_per_1k
    completion_cost = completion_tokens / 1000 * provider_settings.output_token_usd_per_1k

    # 保留 8 位小数，避免小额调用在汇总前被过早舍入成 0。
    return round(prompt_cost + completion_cost, 8)
