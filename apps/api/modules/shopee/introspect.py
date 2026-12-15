"""Lista os campos reais de ProductOfferV2 na sua conta."""
from .client import ShopeeClient

c = ShopeeClient()
print(c.query('{ __type(name: "ProductOfferV2") { fields { name } } }'))
