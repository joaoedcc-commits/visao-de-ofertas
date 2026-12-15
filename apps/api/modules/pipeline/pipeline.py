"""Um ciclo completo: buscar -> filtrar/pontuar -> reconferir -> escrever -> enviar -> registrar."""
import logging
import os
from datetime import datetime
from pathlib import Path

from modules.copywriter.writer import write_message
from modules.db.store import normalizar_nome
from modules.scoring.scorer import Filters, rank
from modules.shopee import cache
from modules.whatsapp.imagem import baixar

log = logging.getLogger("bolsofeliz")
RAIZ = Path(__file__).resolve().parents[4]


def _filters(cfg) -> Filters:
    return Filters(min_commission_rate=cfg["comissao_minima"], min_rating=cfg["nota_minima"],
                   min_sales=cfg["vendas_minimas"], min_price=cfg["preco_minimo"],
                   max_price=cfg["preco_maximo"])


def _alerta(texto: str) -> None:
    """Falha que nao impede o robô de seguir, mas precisa aparecer na revisao diaria.

    Agrupa por causa: uma linha por problema, com contador e primeiro/ultimo
    horario. Sem isso, um erro que se repete a cada ciclo enchia o arquivo e
    empurrava para fora os alertas antigos (que sumiam do historico).
    """
    try:
        pasta = RAIZ / "data"
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / "alertas.txt"
        chave = " ".join(str(texto).split())[:200]
        agora = datetime.now().isoformat(timespec="seconds")
        antigas = arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []
        linhas, achou = [], False
        for linha in antigas:
            partes = linha.split(" | ")
            # formato agregado: "ultimo | xN desde primeiro | causa"
            if len(partes) == 3 and partes[2] == chave:
                try:
                    n = int(partes[1].split(" desde ")[0].lstrip("x")) + 1
                except ValueError:
                    n = 2
                primeiro = partes[1].split(" desde ", 1)[1] if " desde " in partes[1] else agora
                linhas.append(f"{agora} | x{n} desde {primeiro} | {chave}")
                achou = True
            else:
                linhas.append(linha)
        if not achou:
            linhas.append(f"{agora} | x1 desde {agora} | {chave}")
        arq.write_text("\n".join(linhas[-120:]) + "\n", encoding="utf-8")
    except Exception as e:  # nunca derrubar o ciclo por causa do alarme
        log.warning("Nao consegui gravar o alerta: %s", e)


def _sem_acento(texto) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def e_oculos(nome, cfg) -> bool:
    """So deixa passar oculos de verdade: a busca da Shopee por "oculos" tambem
    traz estojo, cordinha, flanela e lente de contato, que nao interessam."""
    n = _sem_acento(nome)
    deve = [_sem_acento(x) for x in cfg.get("nome_deve_conter") or []]
    nao = [_sem_acento(x) for x in cfg.get("nome_nao_pode_conter") or []]
    if deve and not any(x in n for x in deve):
        return False
    # palavra inteira: "pet" nao pode barrar "competicao", nem "colar" barrar "escolar"
    import re
    return not any(re.search(r"\b" + re.escape(x) + r"\b", n) for x in nao if x)


def collect_candidates(cfg, shopee) -> tuple[list, list]:
    """Varre o nicho inteiro aos poucos: cada ciclo pega uma janela de paginas por
    palavra-chave e guarda em cache, para nao estourar o limite da API.

    Devolve (produtos, falhas). A lista de falhas existe para o ciclo nao
    registrar "sem produto" quando na verdade a busca da Shopee deu erro.
    """
    limite = min(50, int(cfg.get("candidatos_por_busca") or 40))
    total = max(1, int(cfg.get("paginas_por_busca") or 1))
    tamanho = min(3, total)
    ttl = float(cfg.get("cache_busca_minutos") or 0)
    inicio = cache.proxima_janela(total, tamanho, RAIZ / "data" / "pagina_busca.txt")
    # a pagina 1 entra sempre: garante produto mesmo quando o nicho tem menos paginas
    paginas = [1] + [p for p in cache.paginas_da_janela(inicio, tamanho, total) if p != 1]
    seen, out, falhas = set(), [], []
    for kw in cfg["palavras_de_busca"]:
        for page in paginas:
            try:
                nodes, tem_proxima = cache.buscar(shopee, kw, page, ttl, limite)
            except Exception as e:
                log.warning("Busca '%s' pagina %s falhou: %s", kw, page, e)
                falhas.append(f"{kw} p{page}: {str(e)[:120]}")
                break
            for p in nodes:
                iid = str(p.get("itemId"))
                if iid not in seen:
                    seen.add(iid)
                    out.append(p)
            if not tem_proxima:
                break
    log.info("Busca: %d produtos (paginas %s de %d)", len(out), paginas, total)
    return out, falhas


def _nicho_atual() -> str:
    """Nicho do ciclo, gravado pelo rodizio; vira o subId do link para medir o resultado."""
    try:
        return (RAIZ / "data" / "last_keyword.txt").read_text(encoding="utf-8").strip() or "visaodeofertas"
    except FileNotFoundError:
        return "visaodeofertas"


def _enviar_com_foto(wa, group_id, fresh, texto):
    """Envia a imagem + legenda.

    Devolve 'url', 'base64', 'incerto' (pode ter saido) ou None (nao saiu).
    """
    url = fresh.get("imageUrl") or ""
    try:
        wa.send_image(group_id, url, texto)
        return "url"
    except Exception as e:
        if _sem_resposta(e):
            # pode ter saido sem resposta: repetir embutida duplicaria o post no grupo
            log.warning("Sem resposta ao enviar a foto por URL (%s). Nao repito.", e)
            return "incerto"
        log.warning("Foto por URL falhou (%s). Baixando a imagem para enviar embutida.", e)
    try:
        b64, mimetype = baixar(url)
        wa.send_image_bytes(group_id, b64, texto, mimetype)
        log.info("Foto enviada embutida (%s, %d KB)", mimetype, len(b64) * 3 // 4 // 1024)
        return "base64"
    except Exception as e:
        if _sem_resposta(e):
            log.warning("Sem resposta ao enviar a foto embutida (%s). Nao repito.", e)
            return "incerto"
        log.warning("Foto embutida falhou (%s).", e)
        return None


def _sem_resposta(erro) -> bool:
    """True quando o envio pode ter acontecido apesar do erro (timeout/queda de conexao)."""
    from modules.whatsapp.uazapi import UazapiSemResposta
    return isinstance(erro, UazapiSemResposta)


def run_cycle(cfg, shopee, llm, wa, db, now, send, group_id="", slot=None) -> dict:
    nicho = _nicho_atual()
    cands, falhas = collect_candidates(cfg, shopee)
    log.info("%d produtos candidatos encontrados", len(cands))
    if not cands and falhas:
        # busca quebrada (limite da API, credencial, rede) nao e "sem produto"
        erro = f"busca falhou em {len(falhas)} consulta(s): {falhas[0]}"
        log.error(erro)
        _alerta(erro)
        if send:
            db.add(now, "erro", slot, error=erro[:300])
        return {"status": "erro", "error": erro}

    antes = len(cands)
    cands = [p for p in cands if e_oculos(p.get("productName"), cfg)]
    log.info("%d de %d candidatos sao oculos de verdade", len(cands), antes)

    def _aprovados(janela_dias):
        sel = [p for p in cands if not db.recently_sent(p.get("itemId"), now, janela_dias)
               and not db.nome_repetido(p.get("productName"), now, janela_dias)]
        # dois anuncios do mesmo produto no mesmo ciclo: fica so um
        unicos, vistos = [], set()
        for p in sel:
            chave = normalizar_nome(p.get("productName"))
            if chave and chave in vistos:
                continue
            vistos.add(chave)
            unicos.append(p)
        cap = float(cfg.get("desconto_maximo", 60))
        unicos = [p for p in unicos if float(p.get("priceDiscountRate") or 0) <= cap]  # descontos muito altos costumam ser suspeitos
        return rank(unicos, _filters(cfg), cfg.get("pesos"), top=8)

    ranked = _aprovados(float(cfg["nao_repetir_dias"]))
    horas = float(cfg.get("repetir_apos_horas") or 0)
    if not ranked and horas > 0:
        # acabaram os ineditos: vale repetir oculos que ja sairam ha mais de X horas
        ranked = _aprovados(horas / 24)
        log.info("Sem oculos ineditos: repetindo os enviados ha mais de %g horas (%d opcoes)", horas, len(ranked))
    log.info("%d produtos aprovados nos filtros", len(ranked))

    erro_foto = None
    for p in ranked:
        try:
            fresh = shopee.get_product(p["itemId"])
        except Exception as e:
            log.warning("Reconferência falhou (%s): %s", p.get("productName"), e)
            continue
        if not fresh or not fresh.get("offerLink"):
            log.info("Pulado (indisponível): %s", p.get("productName"))
            continue
        old, new = float(p["price"]), float(fresh["price"])
        if old <= 0 or abs(new - old) / old > float(cfg["tolerancia_mudanca_preco"]):
            log.info("Pulado (preço mudou %.2f -> %.2f): %s", old, new, p.get("productName"))
            continue
        fresh["score"] = p["score"]

        link = fresh["offerLink"]
        # settings.json e reescrito pelo rodizio a cada ciclo, entao a opcao tambem
        # pode vir do ambiente (o workflow liga com USAR_LINK_CURTO=1)
        if cfg.get("usar_link_curto") or os.environ.get("USAR_LINK_CURTO") == "1":
            try:
                # subIds = nicho e ID do anuncio: o primeiro diz de qual nicho e
                # o segundo de qual produto veio o clique (o painel de cliques da
                # Shopee nao tem relatorio por produto; ele so mostra o Sub_id).
                # A Shopee so aceita letras e numeros: "cama_mesa_banho" era
                # recusado (invalid sub id) e o post saia sem medicao nenhuma.
                sub = "".join(c for c in nicho if c.isalnum()) or "visaodeofertas"
                item = str(fresh.get("itemId") or p.get("itemId") or "").strip()
                alvo = fresh.get("productLink") or link
                try:
                    link = shopee.short_link(alvo, [sub, item] if item.isdigit() else [sub])
                except Exception as e:
                    # se a Shopee recusar dois subIds, o link nao pode ficar pior
                    # que ontem: volta para o subId so do nicho antes de desistir
                    if not item.isdigit():
                        raise
                    log.warning("Link curto com item falhou, tentando so o nicho: %s", e)
                    link = shopee.short_link(alvo, [sub])
            except Exception as e:
                # segue com o link da oferta, mas fica o alarme: sem link curto o
                # post nao tem subId e a conversao nao entra no peso do nicho
                log.warning("Link curto falhou, usando o link da oferta: %s", e)
                _alerta(f"link curto falhou ({nicho}): {str(e)[:150]}")
        if not link.startswith("https://"):
            log.info("Pulado (link inválido): %s", p.get("productName"))
            continue

        msg = write_message(fresh, link, llm, recent_styles=db.recent_styles(3),
                            show_old_price=bool(cfg.get("mostrar_preco_de", False)),
                            price_note=bool(cfg.get("aviso_preco", True)))
        result = {"status": "simulado", "product": fresh, "link": link, "msg": msg}
        if not send:
            return result
        # Post sem foto nao vale: se a imagem nao sair, tenta o proximo produto do ranking.
        try:
            foto = _enviar_com_foto(wa, group_id, fresh, msg["text"])
        except Exception as e:
            if _sem_resposta(e):
                incerto = "sem resposta no envio da foto: pode ter saido; nao repito este produto"
                # sem alarme, um WhatsApp pendurado parava o grupo em silencio
                _alerta(f"envio sem resposta no WhatsApp ({nicho}): pode nao estar saindo")
                db.add(now, "incerto", slot, fresh, link, msg, error=incerto, nicho=nicho)
                return {**result, "status": "incerto", "error": incerto}
            db.add(now, "erro", slot, fresh, link, msg, error=str(e)[:300])
            return {**result, "status": "erro", "error": str(e)}
        if foto == "incerto":
            incerto = "sem resposta no envio da foto: pode ter saido; nao repito este produto"
            _alerta(f"envio sem resposta no WhatsApp ({nicho}): pode nao estar saindo")
            db.add(now, "incerto", slot, fresh, link, msg, error=incerto, nicho=nicho)
            return {**result, "status": "incerto", "error": incerto}
        if not foto:
            erro_foto = fresh.get("imageUrl") or "sem imageUrl"
            log.warning("Pulado (sem foto): %s", p.get("productName"))
            continue
        db.add(now, "enviado", slot, fresh, link, msg, foto=foto, nicho=nicho)
        return {**result, "status": "enviado", "foto": foto}

    if send and erro_foto:
        # nada saiu porque a foto nao veio: fica registrado, nao passa como "sem produto"
        erro = f"nenhuma foto pode ser enviada (ultima tentativa: {erro_foto})"
        db.add(now, "erro", slot, error=erro[:300])
        return {"status": "erro", "error": erro}

    if send:
        db.add(now, "sem_produto", slot, error="nenhum produto aprovado neste ciclo")
    return {"status": "sem_produto"}
