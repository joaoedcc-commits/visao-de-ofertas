"""Cliente da API de afiliados da Shopee (GraphQL).

ATENÇÃO: nomes de campos e assinatura foram montados a partir de SDKs
da comunidade. Rode `python -m modules.shopee.introspect` com suas
credenciais para confirmar o schema real da sua conta.
"""
import hashlib
import json
import os
import time

import httpx

PRODUCT_FIELDS = """
  itemId productName shopName imageUrl productLink offerLink
  price priceMin priceMax priceDiscountRate sales ratingStar
  commissionRate commission sellerCommissionRate shopeeCommissionRate
"""


class ShopeeError(Exception):
    pass


class ShopeeClient:
    def __init__(self, app_id=None, secret=None, endpoint=None, timeout=30):
        self.app_id = app_id or os.environ.get("SHOPEE_APP_ID", "")
        self.secret = secret or os.environ.get("SHOPEE_APP_SECRET", "")
        self.endpoint = endpoint or os.environ.get(
            "SHOPEE_ENDPOINT", "https://open-api.affiliate.shopee.com.br/graphql"
        )
        self.timeout = timeout
        if not self.app_id or not self.secret:
            raise ShopeeError("Defina SHOPEE_APP_ID e SHOPEE_APP_SECRET no .env")

    def _headers(self, payload: str, ts: int) -> dict:
        raw = f"{self.app_id}{ts}{payload}{self.secret}"
        sig = hashlib.sha256(raw.encode()).hexdigest()
        return {
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={self.app_id}, Timestamp={ts}, Signature={sig}",
        }

    def query(self, gql: str, retries: int = 3) -> dict:
        payload = json.dumps({"query": gql}, separators=(",", ":"))
        for attempt in range(retries):
            ts = int(time.time())
            r = httpx.post(self.endpoint, content=payload,
                           headers=self._headers(payload, ts), timeout=self.timeout)
            if r.status_code in (401, 403):
                raise ShopeeError("Credenciais recusadas pela Shopee")
            data = r.json()
            errors = data.get("errors")
            if errors:
                code = (errors[0].get("extensions") or {}).get("code")
                if code == 10030 and attempt < retries - 1:  # rate limit
                    time.sleep(2 ** attempt)
                    continue
                raise ShopeeError(errors[0].get("message", "Erro na API"))
            return data["data"]
        raise ShopeeError("Falha após tentativas")

    def search_products(self, keyword="", sort_type=2, page=1, limit=50) -> list[dict]:
        return self.search_page(keyword, page=page, limit=limit, sort_type=sort_type)[0]

    def search_page(self, keyword="", page=1, limit=50, sort_type=2) -> tuple[list[dict], bool]:
        """Uma pagina de resultados + se existe proxima (para varrer o nicho inteiro)."""
        kw = f'keyword: {json.dumps(keyword)},' if keyword else ""
        gql = f"""query {{ productOfferV2({kw} sortType: {sort_type}, page: {page}, limit: {limit}) {{
            nodes {{ {PRODUCT_FIELDS} }} pageInfo {{ hasNextPage }} }} }}"""
        data = self.query(gql)["productOfferV2"]
        return data.get("nodes") or [], bool((data.get("pageInfo") or {}).get("hasNextPage"))

    def short_link(self, origin_url: str, sub_ids: list[str] | None = None) -> str:
        subs = f", subIds: {json.dumps(sub_ids)}" if sub_ids else ""
        gql = f"""mutation {{ generateShortLink(input: {{originUrl: {json.dumps(origin_url)}{subs}}}) {{ shortLink }} }}"""
        return self.query(gql)["generateShortLink"]["shortLink"]

    def get_product(self, item_id) -> dict | None:
        """Consulta um produto pelo itemId (usado para reconferir antes de enviar)."""
        gql = f"""query {{ productOfferV2(itemId: {int(item_id)}, page: 1, limit: 1) {{
            nodes {{ {PRODUCT_FIELDS} }} }} }}"""
        nodes = self.query(gql)["productOfferV2"]["nodes"]
        return nodes[0] if nodes else None
