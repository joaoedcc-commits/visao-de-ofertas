"""Histórico de publicações em SQLite (arquivo data/ofertas.db).

SQLite vem com o Python e não exige instalação. A estrutura é simples e
pode ser migrada para PostgreSQL depois, se o volume crescer.
"""
import re
import sqlite3
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path


def normalizar_nome(nome) -> str:
    """Titulo comparavel: sem acento, sem pontuacao, minusculo.

    A Shopee lista o mesmo produto com item_id diferente (anuncio duplicado,
    seller que copiou o titulo), entao o item_id sozinho nao evita repeticao.
    """
    if not nome:
        return ""
    s = unicodedata.normalize("NFKD", str(nome))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    # sem espaco e sem pontuacao: "30cm" e "30 cm" sao o mesmo anuncio
    return re.sub(r"[^a-z0-9]+", "", s)

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  slot TEXT,
  item_id TEXT,
  name TEXT, price REAL, commission_rate REAL, commission REAL, score REAL,
  style TEXT, source TEXT, link TEXT, message TEXT,
  status TEXT NOT NULL,
  error TEXT,
  foto TEXT,
  nome_norm TEXT,
  nicho TEXT
);
CREATE INDEX IF NOT EXISTS ix_posts_item ON posts(item_id, status);
CREATE INDEX IF NOT EXISTS ix_posts_date ON posts(created_at);
"""


class Store:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        # bancos antigos nao tem as colunas novas: ajusta sem perder historico
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(posts)")}
        if "foto" not in cols:
            self.db.execute("ALTER TABLE posts ADD COLUMN foto TEXT")
        if "nome_norm" not in cols:
            self.db.execute("ALTER TABLE posts ADD COLUMN nome_norm TEXT")
        if "nicho" not in cols:
            self.db.execute("ALTER TABLE posts ADD COLUMN nicho TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS ix_posts_nome ON posts(nome_norm, status)")
        faltando = self.db.execute(
            "SELECT id, name FROM posts WHERE nome_norm IS NULL AND name IS NOT NULL").fetchall()
        for linha in faltando:
            self.db.execute("UPDATE posts SET nome_norm=? WHERE id=?",
                            (normalizar_nome(linha[1]), linha[0]))
        self.db.commit()

    def add(self, now, status, slot=None, product=None, link=None, msg=None, error=None, foto=None,
            nicho=None):
        p = product or {}
        m = msg or {}
        self.db.execute(
            "INSERT INTO posts(created_at,slot,item_id,name,price,commission_rate,commission,"
            "score,style,source,link,message,status,error,foto,nome_norm,nicho) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (now.isoformat(timespec="seconds"), slot, str(p.get("itemId", "")) or None,
             p.get("productName"), _num(p.get("price")), _num(p.get("commissionRate")),
             _num(p.get("commission")), p.get("score"), m.get("style"), m.get("source"),
             link, m.get("text"), status, error, foto, normalizar_nome(p.get("productName")),
             nicho))
        self.db.commit()

    # 'incerto' = a mensagem pode ter saido (timeout no envio): conta como enviada
    # para nao repetir o mesmo produto, mas nao entra no total de posts do dia.
    CONTAM_COMO_ENVIADO = ("enviado", "incerto")

    def recently_sent(self, item_id, now, days) -> bool:
        since = (now - timedelta(days=days)).isoformat(timespec="seconds")
        r = self.db.execute("SELECT 1 FROM posts WHERE item_id=? AND status IN (?,?) "
                            "AND created_at>=? LIMIT 1",
                            (str(item_id), *self.CONTAM_COMO_ENVIADO, since)).fetchone()
        return r is not None

    def nome_repetido(self, nome, now, days) -> bool:
        """Mesmo produto com item_id diferente (titulo igual) tambem conta como repetido."""
        chave = normalizar_nome(nome)
        if not chave:
            return False
        since = (now - timedelta(days=days)).isoformat(timespec="seconds")
        r = self.db.execute("SELECT 1 FROM posts WHERE nome_norm=? AND status IN (?,?) "
                            "AND created_at>=? LIMIT 1",
                            (chave, *self.CONTAM_COMO_ENVIADO, since)).fetchone()
        return r is not None

    def sent_today(self, now) -> int:
        d = now.date().isoformat()
        return self.db.execute("SELECT COUNT(*) FROM posts WHERE status='enviado' "
                               "AND substr(created_at,1,10)=?", (d,)).fetchone()[0]

    def slots_done_today(self, now) -> set:
        d = now.date().isoformat()
        rows = self.db.execute("SELECT DISTINCT slot FROM posts WHERE slot IS NOT NULL "
                               "AND substr(created_at,1,10)=?", (d,)).fetchall()
        return {r[0] for r in rows}

    def last_sent_at(self):
        r = self.db.execute("SELECT created_at FROM posts WHERE status='enviado' "
                            "ORDER BY id DESC LIMIT 1").fetchone()
        return datetime.fromisoformat(r[0]) if r else None

    def recent_styles(self, n=3) -> list:
        rows = self.db.execute("SELECT style FROM posts WHERE status='enviado' AND style IS NOT NULL "
                               "ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [r[0] for r in reversed(rows)]

    def history(self, limit=15):
        return self.db.execute("SELECT created_at,status,name,price,commission_rate,style,source,error,foto "
                               "FROM posts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None
