"""Testes do agente de crédito (detecção de intent)."""

from cloud_marketplace_copilot.services.marketplace_credits import detect_credit_request


def test_detect_credit_request_with_amount():
    r = detect_credit_request("Adicionar 5000 créditos na conta do cliente")
    assert r is not None
    assert r[0] == "request"
    assert r[1] == 5000.0


def test_detect_confirm():
    r = detect_credit_request("CONFIRMAR CREDITO 5000")
    assert r is not None
    assert r[0] == "confirm"


def test_detect_unrelated():
    assert detect_credit_request("Qual o saldo do marketplace?") is None


def test_detect_adicionar_creditos_short():
    r = detect_credit_request("Adicionar 5000 créditos")
    assert r is not None
    assert r[1] == 5000.0


def test_detect_adicione_imperativo():
    r = detect_credit_request("adicione 5000 créditos")
    assert r is not None
    assert r[0] == "request"
    assert r[1] == 5000.0
