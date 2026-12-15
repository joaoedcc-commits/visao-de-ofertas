import json
from pathlib import Path

from modules.pipeline.pipeline import e_oculos

CFG = json.loads((Path(__file__).resolve().parents[3] / "settings.json").read_text(encoding="utf-8"))


def test_aceita_oculos():
    for nome in ["Óculos de Sol Feminino Gatinho UV400", "OCULOS POLARIZADO MASCULINO",
                 "Armação de Óculos de Grau Redonda", "Óculos Anti Luz Azul Para Computador"]:
        assert e_oculos(nome, CFG), nome


def test_recusa_acessorios_e_outros():
    for nome in ["Estojo para Óculos Rígido", "Cordão Para Óculos Corrente", "Flanela Limpa Lente Óculos",
                 "Lente de Contato Colorida", "Bolsa Feminina Transversal", "Kit Reparo Parafuso Óculos"]:
        assert not e_oculos(nome, CFG), nome


def test_recusa_coisas_que_nao_sao_oculos_de_usar():
    for nome in ["Óculos de Realidade Virtual VR Box", "Óculos 3D Cinema", "Boné + Óculos Kit Masculino",
                 "Óculos de Festa Fantasia Neon", "Óculos Para Cachorro Pet", "Óculos de Proteção EPI Solda",
                 "Película Protetora para Óculos"]:
        assert not e_oculos(nome, CFG), nome


def test_nota_minima_alta():
    assert CFG["nota_minima"] >= 4.7
    assert CFG["vendas_minimas"] >= 100


def test_palavra_inteira_nao_barra_oculos_bons():
    for nome in ["Óculos de Natação Competição Adulto", "Armação Óculos Infantil Escolar", "Óculos de Sol Gatinho Feminino"]:
        assert e_oculos(nome, CFG), nome
