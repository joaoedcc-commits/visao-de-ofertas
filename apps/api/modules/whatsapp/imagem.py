"""Baixa a foto do produto e entrega pronta para o WhatsApp (base64).

Motivo: quando o envio vai por URL, quem baixa a imagem e a Uazapi. Se a Shopee
recusar aquele download (hotlink, timeout, CDN, webp), a mensagem sai sem foto.
Baixando aqui, o envio leva a imagem junto e nao depende disso.
"""
import base64
import io

import httpx

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
LIMITE_BYTES = 3_500_000  # base64 cresce 4/3: 3,5 MB crus viram ~4,7 MB (a Uazapi aceita ate 5 MB)
LIMITE_B64 = 5_000_000
LADO_MAX = 1600


def baixar(url: str, timeout: int = 25) -> tuple[str, str]:
    """Retorna (base64, mimetype). Levanta ValueError quando nao serve como foto."""
    if not url or not str(url).startswith(("http://", "https://")):
        raise ValueError(f"url de imagem invalida: {url!r}")
    r = httpx.get(url, headers={"User-Agent": UA, "Referer": "https://shopee.com.br/"},
                  timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    dados = r.content
    if not dados:
        raise ValueError("imagem vazia")
    tipo = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo in ("image/jpeg", "image/jpg") and len(dados) <= LIMITE_BYTES:
        b64 = base64.b64encode(dados).decode()
        if len(b64) <= LIMITE_B64:
            return b64, "image/jpeg"
    if not tipo.startswith("image/"):
        raise ValueError(f"conteudo nao e imagem ({tipo or 'sem tipo'})")
    # webp, png ou jpeg grande demais: converte para jpeg no tamanho que o WhatsApp aceita
    return base64.b64encode(_converter(dados)).decode(), "image/jpeg"


def _converter(dados: bytes) -> bytes:
    try:
        from PIL import Image
    except Exception as e:  # sem Pillow so da para enviar jpeg pronto
        raise ValueError(f"imagem precisa de conversao e o Pillow nao esta instalado ({e})")
    img = Image.open(io.BytesIO(dados))
    img.load()
    if img.mode not in ("RGB", "L"):
        fundo = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            fundo.paste(img, mask=img.split()[-1])
        else:
            fundo.paste(img.convert("RGB"))
        img = fundo
    elif img.mode == "L":
        img = img.convert("RGB")
    img.thumbnail((LADO_MAX, LADO_MAX))
    for qualidade in (85, 75, 65, 55, 45):
        saida = io.BytesIO()
        img.save(saida, format="JPEG", quality=qualidade, optimize=True)
        if saida.tell() <= LIMITE_BYTES:
            return saida.getvalue()
    raise ValueError("imagem grande demais mesmo depois de converter")