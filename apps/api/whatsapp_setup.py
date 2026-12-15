"""Ferramenta de conexão com o WhatsApp.

Uso (dentro de apps/api):
  python whatsapp_setup.py conectar   -> mostra o QR Code no navegador
  python whatsapp_setup.py status     -> diz se o WhatsApp está conectado
  python whatsapp_setup.py grupos     -> lista seus grupos e os IDs (grupos oculos = só os com 'oculos' no nome)
  python whatsapp_setup.py teste      -> envia UMA mensagem de teste ao grupo do .env
"""
import os
import sys
import time
import webbrowser
from pathlib import Path

from modules.config import load_env

load_env()
from modules.whatsapp.uazapi import UazapiClient as EvolutionClient, UazapiError as EvolutionError  # noqa: E402


def qr_html(base64_img: str) -> Path:
    f = Path(__file__).with_name("qrcode.html")
    f.write_text(f"""<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="10">
<title>QR Code - Visão de Ofertas</title></head>
<body style="font-family:sans-serif;text-align:center;padding:40px">
<h2>Escaneie com o WhatsApp do número do Visão de Ofertas</h2>
<p>WhatsApp &gt; Configurações &gt; Dispositivos conectados &gt; Conectar dispositivo</p>
<img src="{base64_img}" style="width:320px"><p>Esta página atualiza sozinha a cada 10 segundos.</p>
</body></html>""", encoding="utf-8")
    return f


def _sem_acento(texto) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def conectar(c: EvolutionClient):
    try:
        c.create_instance()
        print("Instância criada.")
    except EvolutionError as e:
        if "already" in str(e).lower() or "403" in str(e) or "in use" in str(e).lower():
            print("A instância já existia, vou reutilizá-la.")
        else:
            raise
    opened = False
    for _ in range(24):  # ~2 minutos
        if c.state() == "open":
            print("WhatsApp CONECTADO!")
            return
        qr = c.connect().get("base64")
        if qr:
            f = qr_html(qr)
            if not opened:
                webbrowser.open(f.as_uri()); opened = True
                print("Abri o QR Code no navegador. Escaneie com o celular.")
        time.sleep(5)
    print("Tempo esgotado. Rode o comando de novo para gerar outro QR Code.")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    c = EvolutionClient()
    try:
        if cmd == "conectar":
            conectar(c)
        elif cmd == "status":
            print("Estado:", c.state(), "(open = conectado)")
        elif cmd == "grupos":
            # filtro opcional (python whatsapp_setup.py grupos oculos): no GitHub o log
            # e publico, entao la so aparecem os grupos com esse pedaco no nome
            filtro = _sem_acento(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else ""
            achou = 0
            for g in c.groups():
                if filtro and filtro not in _sem_acento(g["nome"]):
                    continue
                achou += 1
                print(f"{g['nome']}\n   ID: {g['id']}")
            if not achou:
                print("Nenhum grupo encontrado" + (f" com '{sys.argv[2]}' no nome." if filtro else "."))
        elif cmd == "teste":
            gid = os.environ.get("WHATSAPP_GROUP_ID", "")
            if not gid:
                raise SystemExit("Preencha WHATSAPP_GROUP_ID no .env (use: python whatsapp_setup.py grupos)")
            c.send_text(gid, "✅ Teste do sistema Visão de Ofertas. Se você recebeu isto, a conexão funciona!")
            print("Mensagem de teste enviada.")
        else:
            print(__doc__)
    except EvolutionError as e:
        raise SystemExit(f"Erro: {e}")
    except Exception as e:
        raise SystemExit(f"Não consegui falar com a API do WhatsApp ({e}). "
                         "Confira UAZAPI_URL e UAZAPI_INSTANCE_TOKEN.")


if __name__ == "__main__":
    main()
