"""Token optimization hints from intent."""

from __future__ import annotations

from app.config.settings import Settings
from app.intent.schemas import EnterpriseIntent, RuntimeRoutePlan, SecurityRisk


class TokenOptimizationEngine:
    def __init__(self, settings: Settings | None = None) -> None:
        from app.config.settings import get_settings

        self._settings = settings or get_settings()

    def apply(self, plan: RuntimeRoutePlan) -> RuntimeRoutePlan:
        s = self._settings
        base_tokens = s.prompt_max_total_tokens
        saved = 0

        if plan.intent == EnterpriseIntent.small_talk:
            plan.prompt_max_tokens_hint = min(base_tokens, 2048)
            plan.skip_heavy_context = True
            saved = int(base_tokens * 0.6)
        elif plan.intent == EnterpriseIntent.general_knowledge:
            plan.prompt_max_tokens_hint = min(base_tokens, 4096)
            plan.skip_heavy_context = True
            saved = int(base_tokens * 0.45)
        elif plan.security_risk in (SecurityRisk.high, SecurityRisk.medium):
            plan.prompt_max_tokens_hint = min(base_tokens, 3072)
            plan.skip_heavy_context = True
            saved = int(base_tokens * 0.35)
        elif not plan.requires_rag:
            plan.prompt_max_tokens_hint = min(base_tokens, 6144)
            saved = int(base_tokens * 0.25)
        else:
            plan.prompt_max_tokens_hint = base_tokens

        if not plan.requires_rag:
            plan.rag_top_k_hint = 0
            saved += 800
        elif plan.intent == EnterpriseIntent.rag_required:
            plan.rag_top_k_hint = s.rag_llm_top_k
        else:
            plan.rag_top_k_hint = max(2, s.rag_llm_top_k - 1)

        plan.estimated_tokens_saved = max(0, saved)
        return plan
