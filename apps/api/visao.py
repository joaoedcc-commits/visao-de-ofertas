"""Comando principal do Visão de Ofertas (robô de óculos) (rode dentro de apps/api).

  python visao.py testar     -> monta UMA mensagem e mostra na tela (não envia)
  python visao.py enviar-um  -> monta e ENVIA uma mensagem agora ao grupo do .env
  python visao.py rodar      -> fica ligado e publica nos horários do settings.json
  python visao.py ciclo      -> faz UMA verificação (para agendador externo, ex.: GitHub Actions)
  python visao.py historico  -> mostra as últimas publicações
"""
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

try:  # console do Windows não aceita emoji; no Linux (GitHub) já é UTF-8
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from modules.config import load_env

load_env()
from modules.copywriter.writer import make_llm  # noqa: E402
from modules.db.store import Store  # noqa: E402
from modules.pipeline.pipeline import run_cycle  # noqa: E402
from modules.scheduler.schedule import next_due_slot  # noqa: E402
from modules.settings import ROOT, load_settings  # noqa: E402
from modules.shopee.client import ShopeeClient  # noqa: E402
from modules.whatsapp.uazapi import UazapiClient as EvolutionClient  # noqa: E402

(ROOT / "data").mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                    handlers=[logging.StreamHandler(), logging.FileHandler(ROOT / "data" / "log.txt", encoding="utf-8")])
log = logging.getLogger("bolsofeliz")


def show(r: dict):
    if r["status"] == "sem_produto":
        print("\nNenhum produto passou nos filtros agora. Tente outras palavras de busca "
              "ou filtros mais leves no settings.json.")
        return
    if "product" not in r:
        print(f"\nCiclo nao publicou: {r['status']} ({r.get('error') or '-'})")
        return
    p, m = r["product"], r["msg"]
    print("\n" + "=" * 50 + f"\n{m['text']}\n" + "=" * 50)
    print(f"Produto: {p['productName']}\nPreço: R$ {p['price']} | Comissão: {float(p['commissionRate'])*100:.1f}% "
          f"(≈ R$ {p.get('commission')}) | Pontuação: {p['score']}")
    print(f"Estilo: {m['style']} | Texto escrito por: {m['source']}\nLink: {r['link']}")
    print(f"Foto: {p['imageUrl']}")
    print(f"Resultado: {r['status']}" + (f" ({r.get('error')})" if r.get("error") else ""))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    db = Store(ROOT / "data" / "ofertas.db")
    if cmd == "historico":
        for h in db.history():
            print(f"{h['created_at']} | {h['status']:<11} | {h['name'] or '-'} | R$ {h['price'] or '-'} | {h['style'] or ''} {h['error'] or ''} {('foto:' + h['foto']) if h['foto'] else ''}")
        return
    if cmd not in ("testar", "enviar-um", "rodar", "ciclo"):
        print(__doc__); return

    cfg = load_settings()
    if cmd == "ciclo" and cfg.get("modo") != "automatico":
        # sai antes de exigir as chaves: em modo teste o agendador nao falha a cada 5 minutos
        log.info("Modo teste no settings.json: nada a enviar.")
        return
    shopee, llm = ShopeeClient(), make_llm()
    wa = EvolutionClient() if cmd != "testar" else None
    group = os.environ.get("WHATSAPP_GROUP_ID", "")
    if cmd != "testar" and not group:
        raise SystemExit("Preencha WHATSAPP_GROUP_ID no .env")

    if cmd == "testar":
        show(run_cycle(cfg, shopee, llm, None, db, datetime.now(), send=False))
    elif cmd == "enviar-um":
        show(run_cycle(cfg, shopee, llm, wa, db, datetime.now(), send=True, group_id=group))
    elif cmd == "ciclo":
        if cfg.get("modo") != "automatico":
            log.info("Modo teste no settings.json: nada a enviar.")
            return
        now = datetime.now()
        slot = next_due_slot(now, cfg, db.slots_done_today(now), db.sent_today(now), db.last_sent_at())
        if not slot:
            log.info("Fora do horário (%s). Nada a fazer.", now.strftime("%d/%m %H:%M"))
            return
        log.info("Hora de publicar (horário %s)", slot)
        try:
            show(run_cycle(cfg, shopee, llm, wa, db, now, send=True, group_id=group, slot=slot))
        except Exception as e:
            log.error("Erro no ciclo: %s", e)
            db.add(now, "erro", slot, error=str(e)[:300])
    else:
        if cfg["modo"] != "automatico":
            raise SystemExit('O "modo" no settings.json está como "teste". Troque para "automatico" '
                             "quando quiser que o sistema envie de verdade.")
        log.info("Automação ligada. Para parar, aperte Ctrl+C.")
        while True:
            cfg = load_settings()  # relê a cada volta: você pode editar sem reiniciar
            now = datetime.now()
            slot = next_due_slot(now, cfg, db.slots_done_today(now), db.sent_today(now), db.last_sent_at())
            if slot and cfg["modo"] == "automatico":
                log.info("Hora de publicar (horário %s)", slot)
                try:
                    show(run_cycle(cfg, shopee, llm, wa, db, now, send=True, group_id=group, slot=slot))
                except Exception as e:
                    log.error("Erro no ciclo: %s", e)
                    db.add(now, "erro", slot, error=str(e)[:300])
            time.sleep(30)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAutomação parada.")
