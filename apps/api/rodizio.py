"""Rodizio de nichos: antes de cada ciclo, troca as palavras de busca
para o proximo nicho da fila e grava o nicho usado em data/last_keyword.txt.

Assim os posts variam entre os tipos de óculos (sol, grau, luz azul...).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NICHOS = {
    "sol_feminino": [
        "óculos de sol feminino", "óculos de sol gatinho", "óculos de sol grande feminino",
        "óculos de sol quadrado feminino", "óculos de sol redondo feminino",
    ],
    "sol_masculino": [
        "óculos de sol masculino", "óculos de sol aviador", "óculos de sol quadrado masculino",
        "óculos de sol espelhado", "óculos de sol masculino esportivo",
    ],
    "polarizado": [
        "óculos polarizado", "óculos de sol polarizado masculino",
        "óculos de sol polarizado feminino", "óculos polarizado uv400",
    ],
    "armacao": [
        "armação de óculos", "armação de óculos feminina", "armação de óculos masculina",
        "armação óculos de grau", "armação óculos redonda",
    ],
    "luz_azul": [
        "óculos luz azul", "óculos anti luz azul", "óculos para computador",
        "óculos blue light",
    ],
    "esportivo": [
        "óculos esportivo", "óculos ciclismo", "óculos de corrida", "óculos de natação",
    ],
    "infantil": [
        "óculos de sol infantil", "armação de óculos infantil", "óculos infantil",
    ],
}

# Nichos com prioridade aparecem duas vezes na fila (o dobro de chance).
PRIORIDADE = ["sol_feminino", "sol_masculino", "polarizado"]

# Nichos sem prioridade: entram entre os de prioridade, um a um.
OUTROS = ["armacao", "luz_azul", "esportivo", "infantil"]

# Ordem unica (para relatorios e para saber quais nichos existem).
ORDEM = PRIORIDADE + OUTROS


PESO_ARQUIVO = "nichos_peso.json"


def _pesos() -> dict:
    """Rodadas de cada nicho = base (2 para prioridade) x multiplicador medido.

    O multiplicador vem de data/nichos_peso.json, escrito pelo checar_visitas.py
    a partir dos cliques (ou, sem cliques recentes, das conversoes) da Shopee.
    O multiplicador so soma rodadas: nicho prioritario nao perde a prioridade
    por ter saido mais vezes.

    Como cada rodada e um numero inteiro, a sobra do arredondamento vai para
    quem tem a maior fracao: um nicho com 1,47x nao perde o ganho por causa do
    round().
    """
    try:
        extra = json.loads((ROOT / "data" / PESO_ARQUIVO).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        extra = {}
    bruto = {}
    for nicho in ORDEM:
        base = 2 if nicho in PRIORIDADE else 1
        try:
            mult = float(extra.get(nicho, 1))
        except (TypeError, ValueError):
            mult = 1
        bruto[nicho] = min(8.0, base * max(1.0, mult))
    pesos = {n: max(1, int(v)) for n, v in bruto.items()}
    alvo = max(len(ORDEM), round(sum(bruto.values())))
    sobra = alvo - sum(pesos.values())
    fracao = sorted(ORDEM, key=lambda n: -(bruto[n] - int(bruto[n])))
    for nicho in fracao[:max(0, sobra)]:
        pesos[nicho] = min(8, pesos[nicho] + 1)
    return pesos


def _sequencia(pesos: dict) -> list:
    """Distribui as rodadas sem dois nichos iguais seguidos.

    Entre nichos com a mesma contagem, entra primeiro o que ficou mais tempo
    sem sair: assim as duas rodadas de um nicho nao caem lado a lado no fim.
    """
    fila = []
    for nicho, peso in pesos.items():
        fila += [nicho] * int(peso)
    saida, anterior, ultimo = [], None, {}
    while fila:
        # mais pesado primeiro; no empate, quem saiu ha mais tempo
        fila.sort(key=lambda n: (-fila.count(n), ultimo.get(n, -1)))
        escolha = next((n for n in fila if n != anterior), fila[0])
        saida.append(escolha)
        fila.remove(escolha)
        anterior = escolha
        ultimo[escolha] = len(saida)
    return saida


def main():
    estado = ROOT / "data" / "last_keyword.txt"
    posicao = ROOT / "data" / "posicao_rodizio.txt"
    sequencia = _sequencia(_pesos())
    try:
        anterior = estado.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        anterior = ""
    try:
        pos = int(posicao.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        # primeira vez: continua de onde o rodizio antigo parou, se der
        pos = sequencia.index(anterior) if anterior in sequencia else -1

    pos = (pos + 1) % len(sequencia)
    proximo = sequencia[pos]

    cfg_path = ROOT / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    cfg["palavras_de_busca"] = NICHOS[proximo]
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8")

    estado.parent.mkdir(parents=True, exist_ok=True)
    estado.write_text(proximo, encoding="utf-8")
    posicao.write_text(str(pos), encoding="utf-8")
    print(f"nicho do ciclo: {proximo} ({pos + 1}/{len(sequencia)})")


if __name__ == "__main__":
    main()
