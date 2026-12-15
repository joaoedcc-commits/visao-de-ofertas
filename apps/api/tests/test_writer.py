import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from modules.copywriter.writer import (write_message, validate, validate_hook, BRAND, build_message,
                                       derived_old_price, clean_name, parse_gemini, parse_openai, parse_ollama)

P = dict(productName="Escorredor de louças dobrável", price="25.99",
         priceDiscountRate=30, sales=5669, ratingStar="4.8")
LINK = "https://s.shopee.com.br/abc"

def good(system, user): return "Olha que achadinho útil pra cozinha! ✨"
def with_numbers(system, user): return "Leve por R$ 19,91 com 80% OFF!"
def boom(system, user): raise RuntimeError("x")

def test_first_line_is_product_name_and_message_valid():
    r = write_message(P, LINK, good)
    assert r["text"].splitlines()[0] == "*Escorredor de louças dobrável*"
    assert r["source"] == "ia" and not validate(r["text"], P, LINK)
    assert "R$ 25,99" in r["text"] and "30% OFF" in r["text"] and "5.669 vendidos" in r["text"]

def test_no_old_price_by_default():
    t = write_message(P, LINK, good)["text"]
    assert "De ~" not in t

def test_old_price_derived_only_when_enabled():
    assert derived_old_price(P) == 37.13  # 25,99 / 0,70
    t = write_message(P, LINK, good, show_old_price=True)["text"]
    assert "De ~R$ 37,13~ por *R$ 25,99*" in t and not validate(t, P, LINK, True)
    assert derived_old_price(dict(P, priceDiscountRate=0)) is None
    assert derived_old_price(dict(P, priceDiscountRate=90)) is None

def test_hook_with_numbers_rejected_uses_safe_hook():
    r = write_message(P, LINK, with_numbers)
    assert r["source"] == "modelo" and "19,91" not in r["text"] and not validate(r["text"], P, LINK)

def test_forbidden_words_rejected():
    assert validate_hook("Produto exclusivo e original!", P)
    assert not validate_hook("Olha que achadinho! 😍", P)

def test_llm_failure_uses_safe_hook():
    r = write_message(P, LINK, boom)
    assert r["source"] == "modelo" and LINK in r["text"]

def test_retry_gets_feedback():
    seen = []
    def llm(s, u):
        seen.append(u)
        return "Por R$ 10,00!" if len(seen) == 1 else "Boa oportunidade! 🎯"
    r = write_message(P, LINK, llm)
    assert r["source"] == "ia" and "recusada" in seen[1]

def test_name_with_percent_and_digits_is_valid():
    p = dict(P, productName="Toalha 100% algodão 70x140cm")
    r = write_message(p, LINK, good)
    assert not validate(r["text"], p, LINK)

def test_long_name_truncated():
    assert len(clean_name("palavra " * 30)) <= 95

def test_parsers():
    assert parse_gemini({"candidates": [{"content": {"parts": [{"text": "oi "}, {"text": "mundo"}]}}]}) == "oi mundo"
    assert parse_openai({"choices": [{"message": {"content": " oi "}}]}) == "oi"
    assert parse_ollama({"message": {"content": " oi "}}) == "oi"

def test_price_note_default_and_optional():
    assert "Preços e cupons podem variar" in write_message(P, LINK, good)["text"]
    t = write_message(P, LINK, good, price_note=False)["text"]
    assert "cupons" not in t and not validate(t, P, LINK)
    assert not validate(write_message(P, LINK, good)["text"], P, LINK)

def test_real_case_old_price_is_close_to_shopee_page():
    real = dict(P, price="54.95", priceDiscountRate=45)
    assert abs(derived_old_price(real) - 99.90) <= 0.02  # página mostra R$ 99,90
