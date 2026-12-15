"""Gera as senhas do WhatsApp/banco e grava no .env (só se estiverem vazias)."""
import secrets
from pathlib import Path

from modules.config import load_env

path = load_env()
if not path:
    raise SystemExit("Arquivo .env não encontrado. Ele deve estar na pasta visao-de-ofertas.")

p = Path(path)
lines = p.read_text(encoding="utf-8-sig").splitlines()
need = {"UAZAPI_INSTANCE_TOKEN": "", "DB_PASSWORD": secrets.token_hex(16),
        "UAZAPI_URL": "", "WHATSAPP_INSTANCE": "visaodeofertas",
        "WHATSAPP_GROUP_ID": ""}
done = []
for k, v in need.items():
    idx = next((i for i, l in enumerate(lines) if l.strip().startswith(k + "=")), None)
    if idx is None:
        lines.append(f"{k}={v}"); done.append(k)
    elif not lines[idx].split("=", 1)[1].strip() and v:
        lines[idx] = f"{k}={v}"; done.append(k)
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Atualizado:", p)
print("Campos preenchidos agora:", ", ".join(done) or "nenhum (já estava tudo certo)")
