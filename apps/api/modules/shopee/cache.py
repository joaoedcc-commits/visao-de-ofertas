"""Cache em disco das buscas da Shopee.

Explorar o nicho inteiro custa varias paginas por palavra-chave, e a API tem
limite de chamadas (erro 10030). O cache evita repetir a mesma pagina dentro
da janela configurada em `cache_busca_minutos`.
"""
import json
import time
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[4] / "data" / "cache_busca.json"


def _ler_tudo() -> dict:
    try:
        return json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _gravar_tudo(dados: dict) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def buscar(shopee, palavra: str, pagina: int, ttl_min: float, limite: int = 50):
    """Devolve (produtos, tem_proxima). Usa o cache quando ainda esta valido."""
    if ttl_min <= 0:  # cache desligado
        return shopee.search_page(palavra, page=pagina, limit=limite)
    chave = f"{palavra}|{pagina}|{limite}"
    agora = time.time()
    dados = _ler_tudo()
    item = dados.get(chave)
    if item and agora - float(item.get("ts", 0)) < ttl_min * 60:
        return item.get("nodes") or [], bool(item.get("tem_proxima"))

    nodes, tem_proxima = shopee.search_page(palavra, page=pagina, limit=limite)
    dados[chave] = {"ts": agora, "nodes": nodes, "tem_proxima": tem_proxima}
    # descarta o que ja venceu para o arquivo nao crescer sem fim
    validade = ttl_min * 60
    dados = {k: v for k, v in dados.items() if agora - float(v.get("ts", 0)) < validade * 4}
    _gravar_tudo(dados)
    return nodes, tem_proxima


def proxima_janela(total_paginas: int, tamanho: int, arquivo: Path) -> int:
    """Pagina inicial desta rodada; avanca a janela a cada ciclo e volta ao inicio."""
    try:
        atual = int(arquivo.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        atual = 1
    atual = ((atual - 1) % max(1, total_paginas)) + 1
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    proxima = ((atual - 1 + tamanho) % max(1, total_paginas)) + 1
    arquivo.write_text(str(proxima), encoding="utf-8")
    return atual


def paginas_da_janela(inicio: int, tamanho: int, total: int) -> list[int]:
    return [((inicio - 1 + i) % total) + 1 for i in range(min(tamanho, total))]
