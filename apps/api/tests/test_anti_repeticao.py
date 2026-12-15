"""Testes da anti-repeticao, do envio sem resposta e da janela de busca."""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
from modules.db.store import Store, normalizar_nome  # noqa: E402
from modules.pipeline.pipeline import run_cycle  # noqa: E402
from modules.shopee import cache  # noqa: E402
from modules.whatsapp.uazapi import UazapiSemResposta  # noqa: E402

CFG = {"modo": "automatico", "mensagens_por_dia": 3, "horarios": ["09:00", "12:00", "15:00"],
       "variacao_minutos": 10, "tolerancia_minutos": 120, "intervalo_minimo_minutos": 60,
       "dias_da_semana": [0, 1, 2, 3, 4, 5, 6], "palavras_de_busca": ["a"],
       "candidatos_por_busca": 10, "comissao_minima": 0.05, "preco_minimo": 10,
       "preco_maximo": 150, "nota_minima": 4.5, "vendas_minimas": 100,
       "nao_repetir_dias": 30, "tolerancia_mudanca_preco": 0.02, "usar_link_curto": False,
       "pesos": None, "desconto_maximo": 60, "mostrar_preco_de": False}

NOW = datetime(2026, 12, 5, 12, 5)


def prod(i="1", nome=None, price="39.90", **kw):
    d = dict(itemId=i, productName=nome or f"Produto {i}", imageUrl="http://i/x.jpg",
             offerLink=f"https://s.shopee.com.br/{i}", price=price, commissionRate="0.10",
             commission="3.9", sales=2000, ratingStar="4.8", priceDiscountRate=30)
    d.update(kw)
    return d


class FakeShopee:
    def __init__(self, items):
        self.items = items

    def search_page(self, kw, page=1, limit=50, sort_type=2):
        return list(self.items), False

    def get_product(self, iid):
        return next((p for p in self.items if str(p["itemId"]) == str(iid)), None)


class FakeWA:
    def __init__(self):
        self.sent = []

    def send_image(self, g, url, cap):
        self.sent.append(("img", url))

    def send_image_bytes(self, g, b64, cap, mimetype):
        self.sent.append(("b64", b64[:8]))


def llm(system, user):
    return "Olha esse achadinho! 😍"


def test_titulo_igual_com_item_id_diferente_conta_como_repetido():
    db = Store(":memory:")
    db.add(NOW, "enviado", None, {"itemId": "1", "productName": "Chaleira Elétrica 1,5L"})
    assert db.nome_repetido("Chaleira Eletrica 1.5 L", NOW, 30)
    assert normalizar_nome("Tábua 30cm") == normalizar_nome("tabua 30 cm")
    assert not db.nome_repetido("Outro produto", NOW, 30)


def test_dois_anuncios_iguais_no_mesmo_ciclo_sai_um():
    db, wa = Store(":memory:"), FakeWA()
    iguais = [prod("1", "Tábua de Corte 30cm"), prod("2", "Tabua de corte 30 cm")]
    r = run_cycle(CFG, FakeShopee(iguais), llm, wa, db, NOW, True, "g", "12:00")
    assert r["status"] == "enviado" and len(wa.sent) == 1


def test_timeout_no_envio_marca_incerto_alerta_e_nao_repete(tmp_path, monkeypatch):
    from modules.pipeline import pipeline
    monkeypatch.setattr(pipeline, "RAIZ", tmp_path)
    db = Store(":memory:")

    class SemResposta(FakeWA):
        def send_image(self, *a):
            raise UazapiSemResposta("timeout")

    r = run_cycle(CFG, FakeShopee([prod("1")]), llm, SemResposta(), db, NOW, True, "g", "12:00")
    assert r["status"] == "incerto"
    assert db.sent_today(NOW) == 0  # nao conta como post do dia
    # o mesmo produto nao volta (pode ter saido), mas outro produto ainda sai
    assert db.recently_sent("1", NOW, 30)
    # WhatsApp pendurado nao pode parar o grupo em silencio
    alerta = (tmp_path / "data" / "alertas.txt").read_text(encoding="utf-8")
    assert "sem resposta no WhatsApp" in alerta
    linha = db.db.execute("SELECT nicho FROM posts WHERE status='incerto'").fetchone()
    assert linha["nicho"] == "visaodeofertas"
    enviados = FakeWA()
    r2 = run_cycle(CFG, FakeShopee([prod("1"), prod("2")]), llm, enviados, db, NOW, True, "g", "12:01")
    assert r2["status"] == "enviado" and r2["link"].endswith("2")


def test_alerta_agrupa_causa_repetida(tmp_path, monkeypatch):
    from modules.pipeline import pipeline
    monkeypatch.setattr(pipeline, "RAIZ", tmp_path)
    causa = "link curto falhou (natal): limite"
    pipeline._alerta(causa)
    pipeline._alerta("outra falha")
    pipeline._alerta(causa)
    linhas = (tmp_path / "data" / "alertas.txt").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 2  # a mesma causa nao repete linha
    assert linhas[0].split(" | ")[2] == causa and "x2 desde" in linhas[0]


def test_busca_quebrada_nao_vira_sem_produto():
    db = Store(":memory:")

    class Quebrada:
        def search_page(self, *a, **kw):
            raise RuntimeError("rate limit 10030")

    r = run_cycle(CFG, Quebrada(), llm, FakeWA(), db, NOW, True, "g", "12:00")
    assert r["status"] == "erro" and "10030" in r["error"]
    linha = db.history(1)[0]
    assert linha["status"] == "erro" and "10030" in linha["error"]


def test_janela_de_busca_avanca_sem_repetir(tmp_path):
    arq = tmp_path / "pagina.txt"
    sequencia = [cache.proxima_janela(20, 3, arq) for _ in range(7)]
    assert sequencia == [1, 4, 7, 10, 13, 16, 19]
    assert cache.paginas_da_janela(20, 3, 20) == [20, 1, 2]
    assert cache.paginas_da_janela(2, 3, 2) == [2, 1]


def test_peso_do_rodizio_usa_conversao_por_post_e_inclui_nicho_zerado():
    # checar_visitas.py fica no repositorio, nao dentro do app.zip
    checar_visitas = pytest.importorskip("checar_visitas")
    # amostra cheia (20+ conversoes): peso bruto vale inteiro
    contagem = {"natal": 12, "jardim": 8, "skincare": 0}
    envios = {"natal": 10, "jardim": 10, "skincare": 10}
    pesos = checar_visitas.multiplicadores(contagem, envios, ["natal", "jardim", "skincare"])
    assert set(pesos) == {"natal", "jardim", "skincare"}
    assert pesos["skincare"] < 1              # nicho zerado cai, mas com 10 posts nao desaba
    assert pesos["natal"] > pesos["jardim"] > pesos["skincare"]
    # mesmo total de conversoes, mas natal com menos posts = melhor por post
    pesos = checar_visitas.multiplicadores({"natal": 10, "jardim": 10},
                                           {"natal": 5, "jardim": 20}, ["natal", "jardim"])
    assert pesos["natal"] > pesos["jardim"]
    # uma venda num nicho com 2 posts nao pode virar 4x (amostra encolhe por nicho)
    pesos = checar_visitas.multiplicadores({"natal": 1, "jardim": 1},
                                           {"natal": 2, "jardim": 47}, ["natal", "jardim"])
    assert pesos["natal"] > pesos["jardim"]
    assert pesos["natal"] <= 1.3
    # nicho sem post no periodo nao tem evidencia: fica no peso base
    pesos = checar_visitas.multiplicadores({"natal": 1}, {"natal": 5, "jardim": 0},
                                           ["natal", "jardim"])
    assert pesos["jardim"] == 1.0
    assert checar_visitas.multiplicadores({}, {}, ["natal"]) == {}


def test_sem_inedito_repete_so_o_enviado_ha_mais_de_72_horas():
    from datetime import timedelta
    cfg = {**CFG, "repetir_apos_horas": 72}
    db = Store(":memory:")
    db.add(NOW - timedelta(hours=80), "enviado", None, {"itemId": "1", "productName": "Oculos Antigo"})
    db.add(NOW - timedelta(hours=10), "enviado", None, {"itemId": "2", "productName": "Oculos Recente"})
    itens = [prod("1", "Oculos Antigo"), prod("2", "Oculos Recente")]
    r = run_cycle(cfg, FakeShopee(itens), llm, FakeWA(), db, NOW, True, "g", "12:00")
    assert r["status"] == "enviado" and str(r["product"]["itemId"]) == "1"
    # sem a regra das 72 horas, nada sai
    db2 = Store(":memory:")
    db2.add(NOW - timedelta(hours=80), "enviado", None, {"itemId": "1", "productName": "Oculos Antigo"})
    r2 = run_cycle(CFG, FakeShopee([prod("1", "Oculos Antigo")]), llm, FakeWA(), db2, NOW, True, "g", "12:00")
    assert r2["status"] == "sem_produto"
