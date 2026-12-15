"""Gerador de mensagens do Visão de Ofertas.

A mensagem é montada pelo código (nome do produto, preço, desconto, vendas,
nota e link vêm dos dados reais da Shopee). A IA escreve apenas UMA frase de
abertura, sem números. Assim nenhum valor pode ser inventado.
"""
import os
import random
import re

BRAND = "👓 Visão de Ofertas — óculos com desconto todo dia!"

STYLES = {
    "urgencia": "convide a conferir logo, sem prometer prazo nem estoque",
    "economia": "fale em economizar e gastar menos",
    "descontraido": "tom leve e bem-humorado, como uma amiga indicando",
    "beneficios": "diga para que o produto serve, deduzindo só pelo nome",
    "oportunidade": "apresente como uma boa oportunidade de achadinho",
    "mais_vendido": "diga que é um queridinho dos compradores, sem citar números",
}

HOOK_POOL = {
    "urgencia": ["Corre conferir esse achadinho! 🏃‍♀️", "Esse achadinho merece uma olhada agora! 👀",
                 "Vale conferir antes que o preço mude! ⏰"],
    "economia": ["Olha como dá pra economizar nessa! 💰", "Uma ótima chance de gastar menos! 💸",
                 "Economia boa chegando no grupo! 😍"],
    "descontraido": ["Olha o que a gente encontrou pra você! 😍", "Esse aqui chamou nossa atenção! 😄",
                     "Óculos novo do dia chegou! 😎"],
    "beneficios": ["Estilo e proteção pros seus olhos! 😎", "Um achadinho pra deixar a rotina mais prática! ✨",
                   "Olha esse achadinho útil que apareceu! 👏"],
    "oportunidade": ["Boa oportunidade de achadinho no grupo! 🛍️", "Olha essa oportunidade que apareceu! 🎯",
                     "Oportunidade boa pra conferir! 👀"],
    "mais_vendido": ["Esse tá sendo bem procurado por aí! 🔥", "Um queridinho entre os compradores! ⭐",
                     "Produto que tem muita gente comprando! 🛒"],
}

PRICE_NOTE = "💡 Preços e cupons podem variar na Shopee."

CTAS = ["👉 Confira aqui:", "🛒 Aproveite aqui:", "🔗 Veja o produto:"]

HOOK_SYSTEM = """Você escreve UMA frase de abertura para uma mensagem de oferta de óculos num grupo de WhatsApp, em português do Brasil, informal e simpático.

REGRAS OBRIGATÓRIAS:
- Máximo 90 caracteres e no máximo 1 emoji.
- NÃO cite preço, números, porcentagem, vendas, nota nem link.
- NÃO repita o nome do produto.
- NÃO invente características, benefícios, marcas ou promessas: use só o que dá para saber pelo nome.
- NÃO use as palavras: exclusivo, garantido, original, oficial, último, estoque, frete.
- Seja claro e natural. Nada de frases misteriosas ou vazias.
- Responda somente com a frase, sem aspas."""

# Afirmações que a Shopee não informa e que a IA não pode inventar.
FORBIDDEN = ["exclusiv", "garantid", "garantia", "último", "ultimo", "últimas unidades",
             "só hoje", "somente hoje", "apenas hoje", "estoque", "frete",
             "oficial", "original", "importado", "premium", "acaba hoje"]


def brl(value) -> str:
    n = float(value)
    s = f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _int_br(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def pick_style(recent=None) -> str:
    recent = recent or []
    options = [s for s in STYLES if s not in recent[-2:]] or list(STYLES)
    return random.choice(options)


def _discount(p: dict) -> int:
    try:
        return int(round(float(p.get("priceDiscountRate") or 0)))
    except (TypeError, ValueError):
        return 0


def derived_old_price(p: dict):
    """Preço de tabela calculado a partir do desconto que a própria Shopee informa.
    Só é usado se 'mostrar_preco_de' estiver ligado no settings.json."""
    d = _discount(p)
    if 5 <= d <= 80:
        return round(float(p["price"]) / (1 - d / 100), 2)
    return None


def clean_name(name: str, limit=90) -> str:
    name = re.sub(r"\s+", " ", str(name)).strip()
    if len(name) <= limit:
        return name
    cut = name[:limit].rsplit(" ", 1)[0].rstrip(" ,;-/+([")
    return cut + "…"


def build_hook_prompt(p: dict, style: str) -> str:
    return f"Estilo: {STYLES[style]}\nProduto: {clean_name(p['productName'])}"


def clean_hook(raw: str) -> str:
    line = (raw or "").strip().splitlines()[0] if (raw or "").strip() else ""
    return line.strip().strip('"“”*').strip()


def validate_hook(h: str, p: dict) -> list:
    problems = []
    if not h:
        return ["frase vazia"]
    if len(h) > 110:
        problems.append("frase longa demais")
    if re.search(r"\d", h) or "R$" in h or "%" in h or "http" in h.lower():
        problems.append("a frase não pode ter números, preço, porcentagem nem link")
    low = h.lower()
    for term in FORBIDDEN:
        if term in low:
            problems.append(f"palavra não permitida: '{term}'")
    return problems


def build_message(p: dict, link: str, style: str, hook: str, show_old_price=False, price_note=True) -> str:
    price = brl(p["price"])
    old = derived_old_price(p) if show_old_price else None
    price_line = (f"💸 De ~{brl(old)}~ por *{price}*" if old else f"💸 Por apenas *{price}*")
    d = _discount(p)
    discount_line = f"🔥 {d}% OFF" if d >= 5 else ""
    proof = []
    try:
        sales = int(float(p.get("sales") or 0))
        if sales >= 100:
            proof.append(f"🛒 {_int_br(sales)} vendidos")
        rating = float(p.get("ratingStar") or 0)
        if rating >= 4.5:
            proof.append(f"⭐ Nota {rating:.1f}".replace(".", ","))
    except (TypeError, ValueError):
        pass
    proof_line = "  ".join(proof)

    if style == "mais_vendido":
        order = [proof_line, price_line, discount_line]
    elif style == "economia":
        order = [discount_line, price_line, proof_line]
    else:
        order = [price_line, discount_line, proof_line]
    block = "\n".join(x for x in order if x)
    parts = [f"*{clean_name(p['productName'])}*", hook, block, f"{random.choice(CTAS)}\n{link}"]
    if price_note:
        parts.append(PRICE_NOTE)
    parts.append(BRAND)
    return "\n\n".join(parts)


def validate(msg: str, p: dict, link: str, show_old_price=False) -> list:
    problems = []
    name = clean_name(p["productName"])
    text = msg.replace(name, "")  # o nome do produto pode ter números e %
    if msg.count(link) != 1:
        problems.append("link ausente ou repetido")
    if brl(p["price"]) not in msg:
        problems.append("preço correto ausente")
    allowed = {brl(p["price"])}
    old = derived_old_price(p) if show_old_price else None
    if old:
        allowed.add(brl(old))
    for m in re.findall(r"R\$\s*[\d.]+,\d{2}", text):
        if re.sub(r"\s+", " ", m) not in allowed:
            problems.append(f"valor não permitido: {m}")
    for m in re.findall(r"(\d+)\s*%", text):
        if int(m) != _discount(p):
            problems.append(f"porcentagem não permitida: {m}%")
    low = text.lower()
    for term in FORBIDDEN:
        if term in low:
            problems.append(f"afirmação não confirmada nos dados: '{term}'")
    if not msg.startswith(f"*{name}*"):
        problems.append("a primeira linha deve ser o nome do produto")
    if BRAND not in msg:
        problems.append("assinatura ausente")
    return problems


class AnthropicLLM:
    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        if not self.api_key:
            raise RuntimeError("Defina ANTHROPIC_API_KEY no .env")

    def __call__(self, system: str, user: str) -> str:
        import httpx
        r = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": self.model, "max_tokens": 600, "system": system,
                  "messages": [{"role": "user", "content": user}]},
            timeout=60,
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"]).strip()


def parse_gemini(data: dict) -> str:
    cands = data.get("candidates") or []
    if not cands:
        raise RuntimeError("Gemini não retornou resposta")
    parts = (cands[0].get("content") or {}).get("parts") or []
    return "".join(x.get("text", "") for x in parts).strip()


class GeminiLLM:
    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
        if not self.api_key:
            raise RuntimeError("Defina GEMINI_API_KEY no .env")

    def __call__(self, system: str, user: str) -> str:
        import httpx
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
            json={"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": user}]}],
                  "generationConfig": {"maxOutputTokens": 600, "temperature": 0.9}},
            timeout=60,
        )
        r.raise_for_status()
        return parse_gemini(r.json())


def parse_openai(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("A IA não retornou resposta")
    return (choices[0].get("message", {}).get("content") or "").strip()


class GroqLLM:
    """Groq usa API compatível com OpenAI."""

    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.environ.get("GROQ_API_KEY", "")
        self.model = model or os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
        if not self.api_key:
            raise RuntimeError("Defina GROQ_API_KEY no .env")

    def __call__(self, system: str, user: str) -> str:
        import httpx
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
            json={"model": self.model, "temperature": 0.9, "max_tokens": 600,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}]},
            timeout=60,
        )
        r.raise_for_status()
        return parse_openai(r.json())


def parse_ollama(data: dict) -> str:
    msg = (data.get("message") or {}).get("content")
    if not msg:
        raise RuntimeError("O Ollama não retornou resposta")
    return msg.strip()


class OllamaLLM:
    """Ollama local (sem chave) ou Ollama na nuvem (com OLLAMA_API_KEY)."""

    def __init__(self, url=None, model=None, api_key=None):
        self.api_key = api_key or os.environ.get("OLLAMA_API_KEY", "")
        default_url = "https://ollama.com" if self.api_key else "http://localhost:11434"
        self.url = (url or os.environ.get("OLLAMA_URL") or default_url).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL") or (
            "deepseek-v4.1-flash" if self.api_key else "llama3.2")

    def __call__(self, system: str, user: str) -> str:
        import httpx
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": user}]
        if self.api_key:  # nuvem: endpoint compatível com OpenAI
            r = httpx.post(
                f"{self.url}/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}",
                         "Content-Type": "application/json"},
                json={"model": self.model, "messages": messages,
                      "temperature": 0.9, "max_tokens": 600},
                timeout=120,
            )
            r.raise_for_status()
            return parse_openai(r.json())
        r = httpx.post(  # local
            f"{self.url}/api/chat",
            json={"model": self.model, "stream": False,
                  "options": {"temperature": 0.9}, "messages": messages},
            timeout=300,
        )
        r.raise_for_status()
        return parse_ollama(r.json())


def make_llm():
    """Escolhe a IA pelo .env (LLM_PROVIDER=ollama, groq, gemini ou anthropic)."""
    provider = os.environ.get("LLM_PROVIDER", "ollama").lower()
    if provider == "ollama":
        return OllamaLLM()
    if provider == "anthropic":
        return AnthropicLLM()
    if provider == "gemini":
        return GeminiLLM()
    return GroqLLM()


def write_message(p: dict, link: str, llm, recent_styles=None, tries=3, show_old_price=False,
                  price_note=True) -> dict:
    style = pick_style(recent_styles)
    hook, source, feedback = None, "modelo", ""
    for _ in range(tries):
        try:
            raw = llm(HOOK_SYSTEM, build_hook_prompt(p, style) + feedback)
        except Exception:
            break
        h = clean_hook(raw)
        problems = validate_hook(h, p)
        if not problems:
            hook, source = h, "ia"
            break
        feedback = ("\n\nSua frase anterior foi recusada: " + "; ".join(problems)
                    + ". Escreva outra, curta, sem números e sem inventar nada.")
    if not hook:
        hook = random.choice(HOOK_POOL[style])
    text = build_message(p, link, style, hook, show_old_price, price_note)
    if validate(text, p, link, show_old_price):  # rede de segurança
        text = build_message(p, link, style, random.choice(HOOK_POOL[style]), show_old_price, price_note)
        source = "modelo"
    return {"text": text, "style": style, "source": source}
