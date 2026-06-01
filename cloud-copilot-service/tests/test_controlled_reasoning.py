"""Tests for Controlled Enterprise Reasoning RAG."""

from app.config.settings import Settings
from app.controlled_reasoning.classifier import classify_response_type
from app.controlled_reasoning.hallucination_tiers import (
    classify_hallucination_tier,
    has_hard_ungrounded_claims,
)
from app.controlled_reasoning.policies import get_policy
from app.controlled_reasoning.types import HallucinationTier


def test_classify_architecture():
    rt = classify_response_type("Como dimensionar cluster Kubernetes HA em produção?")
    assert rt in ("architecture", "sizing")


def test_classify_factual():
    rt = classify_response_type("Qual a porta padrão do PostgreSQL?")
    assert rt == "factual"


def test_architecture_policy_relaxed():
    p = get_policy("architecture")
    assert p.allow_reasoning is True
    assert p.groundedness_min <= 0.5


def test_hard_claim_tier():
    text = "Seu ambiente suporta exatamente 32 nodes confirmados."
    assert has_hard_ungrounded_claims(text)
    assert classify_hallucination_tier(text) == HallucinationTier.high


def test_soft_inference_low_tier():
    text = "Como recomendação arquitetural, normalmente clusters enterprise usam HA."
    assert classify_hallucination_tier(text, response_type="architecture") == HallucinationTier.low


def test_controlled_enabled_default():
    s = Settings()
    assert s.controlled_reasoning_enabled is True
