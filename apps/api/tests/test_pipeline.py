import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timedelta
from modules.db.store import Store
from modules.pipeline.pipeline import run_cycle
from modules.scheduler.schedule import next_due_slot, effective_times

CFG = {"modo": "automatico", "mensagens_por_dia": 3, "horarios": ["09:00", "12:00", "15:00"],
       "variacao_minutos": 10, "tolerancia_minutos": 120, "intervalo_minimo_minutos": 60,
       "dias_da_semana": [0,1,2,3,4,5,6], "palavras_de_busca": ["a"], "candidatos_por_busca": 10,
       "comissao_minima": 0.05, "preco_minimo": 10, "preco_maximo": 150, "nota_minima": 4.5,
       "vendas_minimas": 100, "nao_repetir_dias": 30, "tolerancia_mudanca_preco": 0.02,
       "usar_link_curto": False, "pesos": None, "desconto_maximo": 60, "mostrar_preco_de": False}

def prod(i="1", price="39.90", **kw):
    d = dict(itemId=i, productName=f"Produto {i}", imageUrl="http://i/x.jpg", offerLink=f"https://s.shopee.com.br/{i}",
             price=price, commissionRate="0.10", commission="3.9", sales=2000, ratingStar="4.8", priceDiscountRate=30)
    d.update(kw); return d

class FakeShopee:
    def __init__(self, items, fresh=None): self.items, self.fresh = items, fresh or {}
    def search_products(self, kw, sort_type=2, limit=10): return list(self.items)
    def search_page(self, kw, page=1, limit=50, sort_type=2): return list(self.items), False
    def get_product(self, iid): return self.fresh.get(str(iid), next((p for p in self.items if str(p["itemId"]) == str(iid)), None))

class FakeWA:
    def __init__(self): self.sent = []
    def send_image(self, g, url, cap): self.sent.append(("img", g, url, cap))
    def send_text(self, g, t): self.sent.append(("txt", g, t))

def llm(system, user):
    return "Olha esse achadinho que apareceu! 😍"

NOW = datetime(2026, 11, 25, 12, 5)

def test_sends_and_records_and_dedupes():
    db, wa = Store(":memory:"), FakeWA()
    r = run_cycle(CFG, FakeShopee([prod("1")]), llm, wa, db, NOW, True, "g@g.us", "12:00")
    assert r["status"] == "enviado" and wa.sent[0][0] == "img" and db.sent_today(NOW) == 1
    r2 = run_cycle(CFG, FakeShopee([prod("1")]), llm, wa, db, NOW, True, "g@g.us", "15:00")
    assert r2["status"] == "sem_produto" and len(wa.sent) == 1  # não repete o produto

def test_test_mode_does_not_send_or_record():
    db, wa = Store(":memory:"), FakeWA()
    r = run_cycle(CFG, FakeShopee([prod("1")]), llm, wa, db, NOW, False)
    assert r["status"] == "simulado" and not wa.sent and db.sent_today(NOW) == 0

def test_skips_when_price_changed():
    db, wa = Store(":memory:"), FakeWA()
    sh = FakeShopee([prod("1")], fresh={"1": prod("1", price="59.90")})
    assert run_cycle(CFG, sh, llm, wa, db, NOW, True, "g", "12:00")["status"] == "sem_produto"

def test_skips_unavailable_and_weak_products():
    db, wa = Store(":memory:"), FakeWA()
    sh = FakeShopee([prod("1", ratingStar="3.9"), prod("2")], fresh={"2": None})
    sh.get_product = lambda iid: None
    assert run_cycle(CFG, sh, llm, wa, db, NOW, True, "g", "12:00")["status"] == "sem_produto"

def test_send_failure_is_recorded_not_counted():
    db = Store(":memory:")
    class Bad(FakeWA):
        def send_image(self, *a): raise RuntimeError("falhou")
        def send_text(self, *a): raise RuntimeError("falhou")
    r = run_cycle(CFG, FakeShopee([prod("1")]), llm, Bad(), db, NOW, True, "g", "12:00")
    assert r["status"] == "erro" and db.sent_today(NOW) == 0 and "12:00" in db.slots_done_today(NOW)

def test_schedule_slot_window_and_limits():
    day = datetime(2026, 11, 25, 0, 0)
    eff = effective_times(day, CFG)
    noon = eff["12:00"]
    assert next_due_slot(noon - timedelta(minutes=1), CFG, set(), 0, None) in (None, "09:00")  # 09:00 já passou da tolerância
    assert next_due_slot(noon, CFG, {"09:00"}, 0, None) == "12:00"
    assert next_due_slot(noon, CFG, {"09:00", "12:00"}, 1, None) is None
    assert next_due_slot(noon, CFG, set(), 3, None) is None  # limite diário
    assert next_due_slot(noon, CFG, set(), 1, noon - timedelta(minutes=10)) is None  # intervalo mínimo
    off = dict(CFG, dias_da_semana=[0])  # só segunda; 25/11/2026 é quarta
    assert next_due_slot(noon, off, set(), 0, None) is None

def test_skips_suspicious_huge_discount():
    db, wa = Store(":memory:"), FakeWA()
    r = run_cycle(CFG, FakeShopee([prod("1", priceDiscountRate=85)]), llm, wa, db, NOW, True, "g", "12:00")
    assert r["status"] == "sem_produto" and not wa.sent

def test_message_starts_with_product_name():
    db, wa = Store(":memory:"), FakeWA()
    r = run_cycle(CFG, FakeShopee([prod("1")]), llm, wa, db, NOW, True, "g", "12:00")
    assert r["msg"]["text"].startswith("*Produto 1*")


class FakeShopeeCurto(FakeShopee):
    def __init__(self, items, falhar_dois=False):
        super().__init__(items); self.subs = []; self.falhar_dois = falhar_dois
    def short_link(self, url, sub_ids=None):
        self.subs.append(list(sub_ids or []))
        if self.falhar_dois and len(sub_ids or []) > 1:
            raise Exception("invalid sub id")
        return "https://s.shopee.com.br/curto"


def test_link_curto_leva_nicho_e_item():
    db, wa = Store(":memory:"), FakeWA()
    sh = FakeShopeeCurto([prod("123")])
    r = run_cycle(dict(CFG, usar_link_curto=True), sh, llm, wa, db, NOW, True, "g", "12:00")
    assert r["status"] == "enviado"
    assert len(sh.subs[0]) == 2 and sh.subs[0][1] == "123"
    assert r["link"] == "https://s.shopee.com.br/curto"


def test_link_curto_cai_para_so_o_nicho_se_shopee_recusar_dois():
    db, wa = Store(":memory:"), FakeWA()
    sh = FakeShopeeCurto([prod("123")], falhar_dois=True)
    r = run_cycle(dict(CFG, usar_link_curto=True), sh, llm, wa, db, NOW, True, "g", "12:00")
    assert r["status"] == "enviado"
    assert len(sh.subs) == 2 and len(sh.subs[1]) == 1
    assert r["link"] == "https://s.shopee.com.br/curto"
