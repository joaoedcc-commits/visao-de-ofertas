"""Regras de horário: quando é a hora de publicar a próxima mensagem."""
import random
from datetime import timedelta


def _hhmm(texto):
    h, m = map(int, texto.split(":"))
    return h, m


def effective_times(now, cfg) -> dict:
    """Gera os horários do dia a partir de janela_inicio/janela_fim e
    mensagens_por_hora (ou da lista 'horarios', se fornecida).
    Cada mensagem recebe um pequeno atraso aleatório (fixo para o dia),
    para não parecer robô."""
    variacao = int(cfg.get("variacao_minutos", 0))
    out = {}
    if "horarios" in cfg:
        horarios = cfg["horarios"]
    else:
        inicio = cfg.get("janela_inicio", "09:00")
        fim = cfg.get("janela_fim", "22:00")
        por_hora = int(cfg.get("mensagens_por_hora", 1))
        hi, mi = _hhmm(inicio)
        hf, mf = _hhmm(fim)
        total_min = (hf * 60 + mf) - (hi * 60 + mi)
        horas = max(1, total_min // 60)
        qtd = max(1, por_hora * horas)
        # distribui os slots de forma uniforme na janela
        if total_min <= 0:
            horarios = [inicio]
        else:
            passo = total_min / qtd
            horarios = []
            for i in range(qtd):
                m = int(hi * 60 + mi + passo * i)
                horarios.append(f"{m // 60:02d}:{m % 60:02d}")
    for h in horarios:
        hh, mm = _hhmm(h)
        base = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        slot = base.strftime("%H:%M")
        jitter = random.Random(f"{now.date()}-{slot}").randint(0, variacao)
        out[slot] = base + timedelta(minutes=jitter)
    return out


def next_due_slot(now, cfg, slots_done, sent_today, last_sent):
    if now.weekday() not in cfg.get("dias_da_semana", range(7)):
        return None
    limite_dia = cfg.get("mensagens_por_dia")  # opcional
    if limite_dia is not None and sent_today >= int(limite_dia):
        return None
    if last_sent and now - last_sent < timedelta(minutes=int(cfg["intervalo_minimo_minutos"])):
        return None
    tol = timedelta(minutes=int(cfg.get("tolerancia_minutos", 120)))
    for slot, when in sorted(effective_times(now, cfg).items(), key=lambda kv: kv[1]):
        if slot in slots_done:
            continue
        if when <= now <= when + tol:
            return slot
    return None