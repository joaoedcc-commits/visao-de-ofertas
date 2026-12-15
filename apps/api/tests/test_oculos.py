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
