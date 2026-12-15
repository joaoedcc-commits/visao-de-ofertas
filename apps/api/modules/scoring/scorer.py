"""Pontuação comercial de produtos (0-100), pesos configuráveis."""
from dataclasses import dataclass
import math

DEFAULT_WEIGHTS = {
    "commission": 0.30,   # % e valor absoluto de comissão
    "conversion": 0.20,   # potencial de venda (vendas + avaliação)
    "discount": 0.15,
    "popularity": 0.15,
    "rating": 0.10,
    "price": 0.10,        # preço competitivo / acessível
}


@dataclass
class Filters:
    min_commission_rate: float = 0.05   # 0.05 = 5%
    min_rating: float = 4.3
    min_sales: int = 50
    min_price: float = 0.0
    max_price: float = 1e9


def _f(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def is_eligible(p: dict, f: Filters) -> tuple[bool, str]:
    price = _f(p.get("price"))
    if not p.get("offerLink"):
        return False, "sem link de afiliado"
    if not p.get("productName") or not p.get("imageUrl"):
        return False, "poucas informações"
    if price <= 0 or not (f.min_price <= price <= f.max_price):
        return False, "preço fora da faixa ou inválido"
    if _f(p.get("commissionRate")) < f.min_commission_rate:
        return False, "comissão abaixo do mínimo"
    if _f(p.get("ratingStar")) < f.min_rating:
        return False, "avaliação baixa"
    if _f(p.get("sales")) < f.min_sales:
        return False, "poucas vendas"
    return True, "ok"


def score(p: dict, weights: dict | None = None) -> float:
    w = weights or DEFAULT_WEIGHTS
    price = _f(p.get("price"))
    rate = _f(p.get("commissionRate"))
    commission_brl = _f(p.get("commission")) or price * rate
    sales = _f(p.get("sales"))
    rating = _f(p.get("ratingStar"))
    discount = _f(p.get("priceDiscountRate")) / 100  # assumido em %

    s_commission = 0.5 * min(rate / 0.20, 1) + 0.5 * min(commission_brl / 10, 1)
    s_pop = min(math.log10(sales + 1) / 4, 1)               # 10 mil vendas = 1.0
    s_rating = max(0, min((rating - 3.5) / 1.5, 1))
    s_discount = min(discount / 0.5, 1)
    s_price = 1.0 if price <= 50 else max(0.2, 1 - (price - 50) / 450)
    s_conv = 0.6 * s_pop + 0.4 * s_rating

    parts = {"commission": s_commission, "conversion": s_conv, "discount": s_discount,
             "popularity": s_pop, "rating": s_rating, "price": s_price}
    total = sum(w[k] * v for k, v in parts.items()) / sum(w.values())
    return round(total * 100, 1)


def rank(products: list[dict], filters: Filters | None = None,
         weights: dict | None = None, top: int = 10) -> list[dict]:
    f = filters or Filters()
    out = []
    for p in products:
        ok, _ = is_eligible(p, f)
        if ok:
            out.append({**p, "score": score(p, weights)})
    return sorted(out, key=lambda x: x["score"], reverse=True)[:top]
