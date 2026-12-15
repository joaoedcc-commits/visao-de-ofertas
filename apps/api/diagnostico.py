"""Mostra os preços que a Shopee informa para o último produto enviado.
Uso (dentro de apps/api):  python diagnostico.py          -> último produto enviado
                           python diagnostico.py 123456   -> produto com esse itemId
"""
import sys

from modules.config import load_env

load_env()
from modules.db.store import Store  # noqa: E402
from modules.settings import ROOT  # noqa: E402
from modules.shopee.client import ShopeeClient  # noqa: E402

db = Store(ROOT / "data" / "ofertas.db")
if len(sys.argv) > 1:
    item_id, name, sent_price, link = sys.argv[1], "", None, ""
else:
    r = db.db.execute("SELECT item_id,name,price,link FROM posts WHERE status='enviado' "
                      "ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        raise SystemExit("Nenhum produto enviado ainda.")
    item_id, name, sent_price, link = r["item_id"], r["name"], r["price"], r["link"]

p = ShopeeClient().get_product(item_id)
if not p:
    raise SystemExit("A Shopee não retornou esse produto agora (pode estar indisponível).")

print("Produto:", p.get("productName") or name)
print("Link enviado:", link or "-")
print("\nPreço gravado quando enviamos :", sent_price)
print("price (API agora)             :", p.get("price"))
print("priceMin (API)                :", p.get("priceMin"))
print("priceMax (API)                :", p.get("priceMax"))
print("priceDiscountRate (API)       :", p.get("priceDiscountRate"))
print("commissionRate / commission   :", p.get("commissionRate"), "/", p.get("commission"))
print("sales / ratingStar            :", p.get("sales"), "/", p.get("ratingStar"))
try:
    lo, hi = float(p["priceMin"]), float(p["priceMax"])
    if abs(hi - lo) > 0.01:
        print(f"\n>> O produto tem VARIAÇÕES de preço (de {lo:.2f} a {hi:.2f}).")
    else:
        print("\n>> O produto tem um preço único na API.")
except (TypeError, ValueError, KeyError):
    print("\n>> A API não informou priceMin/priceMax.")
