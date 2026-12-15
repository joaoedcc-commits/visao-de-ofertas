"""Testa a IA e o gerador de mensagens com um produto de exemplo.
Rode dentro de apps/api:  python testar_ia.py
"""
from modules.config import load_env

print("Arquivo .env:", load_env() or "NÃO ENCONTRADO")

from modules.copywriter.writer import HOOK_SYSTEM, build_hook_prompt, clean_hook, make_llm, pick_style, write_message

produto = {"productName": "Escorredor de louças dobrável de silicone",
           "price": "39.90", "priceDiscountRate": 50, "sales": 1200, "ratingStar": "4.8"}
link = "https://s.shopee.com.br/exemplo"

try:
    llm = make_llm()
except Exception as e:
    raise SystemExit(f"Erro de configuração: {e}")

print("\n--- Teste direto da IA (frase de abertura) ---")
try:
    print(clean_hook(llm(HOOK_SYSTEM, build_hook_prompt(produto, pick_style()))))
except Exception as e:
    raise SystemExit(f"A IA deu erro: {e}")

print("\n--- Mensagem final do sistema ---")
for _ in range(3):
    r = write_message(produto, link, llm)
    print(r["text"])
    print(f"\n(estilo: {r['style']} | frase escrita por: {r['source']})\n" + "-" * 40)
