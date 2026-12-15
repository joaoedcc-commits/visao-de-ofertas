import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from modules.scoring.scorer import rank, is_eligible, Filters

def prod(**kw):
    base = dict(productName="X", imageUrl="u", offerLink="l", price="30",
                commissionRate="0.10", commission="3", sales=2000,
                ratingStar="4.8", priceDiscountRate=40)
    base.update(kw); return base

def test_rejects_without_link():
    assert not is_eligible(prod(offerLink=""), Filters())[0]

def test_rejects_low_rating():
    assert not is_eligible(prod(ratingStar="3.9"), Filters())[0]

def test_popular_cheap_beats_expensive_unknown():
    cheap = prod(productName="barato", sales=8000)
    pricey = prod(productName="caro", price="900", commission="90",
                  commissionRate="0.10", sales=60)
    r = rank([pricey, cheap], Filters())
    assert r[0]["productName"] == "barato"
