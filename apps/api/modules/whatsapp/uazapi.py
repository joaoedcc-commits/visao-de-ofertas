"""Cliente da Uazapi (API remota do WhatsApp).

Autenticação por header 'token' com o token da instância.
Documentação: https://docs.uazapi.com
"""
import os


class UazapiError(Exception):
    pass


class UazapiSemResposta(UazapiError):
    """Nao da para saber se a mensagem saiu (tempo esgotado depois de enviar).

    Repetir nesse caso pode duplicar a mensagem no grupo.
    """


class UazapiClient:
    def __init__(self, url=None, token=None, instance=None):
        self.url = (url or os.environ.get("UAZAPI_URL", "https://appokapi.uazapi.com")).rstrip("/")
        self.token = token or os.environ.get("UAZAPI_INSTANCE_TOKEN", "")
        self.instance = instance or os.environ.get("WHATSAPP_INSTANCE", "visaodeofertas")
        if not self.token:
            raise UazapiError("Defina UAZAPI_INSTANCE_TOKEN no .env")

    def _request(self, method: str, path: str, json=None, params=None, timeout=60):
        import httpx
        try:
            r = httpx.request(method, f"{self.url}{path}", json=json, params=params,
                              headers={"token": self.token}, timeout=timeout)
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError) as e:
            # o pedido chegou a sair: a mensagem pode ter sido enviada, nao repetir as cegas
            raise UazapiSemResposta(f"sem resposta em {path}: {type(e).__name__}") from e
        if r.status_code >= 400:
            raise UazapiError(f"{r.status_code} em {path}: {r.text[:300]}")
        try:
            return r.json()
        except Exception:
            return {}

    @staticmethod
    def _checar_envio(data, path):
        """A Uazapi pode responder 200 com a mensagem marcada como falha: nao deixar passar."""
        if not isinstance(data, dict):
            return data
        msg = data.get("message") if isinstance(data.get("message"), dict) else {}
        erro = data.get("error") or msg.get("error") or ""
        status = str(data.get("status") or msg.get("status") or "").strip().lower()
        if erro:
            raise UazapiError(f"falha em {path}: {str(erro)[:300]}")
        if status in ("failed", "canceled", "cancelled"):
            raise UazapiError(f"falha em {path}: status {status}")
        return data

    # --- compatibilidade com a interface do EvolutionClient ---

    def create_instance(self):
        # Instância já existe (token fornecido). No-op.
        return {"status": "ok"}

    def connect(self):
        """Retorna dict com 'base64' (QR code) para escanear."""
        data = self._request("POST", "/instance/connect")
        # normaliza: uazapi pode retornar qrcode ou base64
        inst = data.get("instance") if isinstance(data.get("instance"), dict) else {}
        qr = (data.get("qrcode") or data.get("base64") or data.get("qr")
              or inst.get("qrcode") or inst.get("base64") or inst.get("qr"))
        if qr and not str(qr).startswith("data:"):
            qr = "data:image/png;base64," + str(qr)
        return {"base64": qr} if qr else data

    def state(self) -> str:
        data = self._request("GET", "/instance/status")
        # uazapi: status 'connected'/'connecting'/'disconnected'
        st = data.get("status") or data.get("state") or "desconhecido"
        if isinstance(st, dict):
            # este servidor responde {"connected": bool, "loggedIn": bool, ...}
            if st.get("connected") and st.get("loggedIn", True):
                return "open"
            inst = data.get("instance") if isinstance(data.get("instance"), dict) else {}
            st = inst.get("status") or ("desconectado" if st.get("connected") is False else "desconhecido")
        # mapeia para o vocabulário do Evolution ('open' = conectado)
        if st in ("connected", "open"):
            return "open"
        return st

    def groups(self) -> list[dict]:
        data = self._request("GET", "/group/list", params={"noParticipants": "true"})
        groups = data.get("groups") or data.get("data") or []
        return [{"id": g.get("JID") or g.get("id"), "nome": g.get("Name") or g.get("name")} for g in groups]

    def send_text(self, group_id: str, text: str, delay_ms: int = 1500):
        data = self._request("POST", "/send/text", json={
            "number": group_id, "text": text, "delay": delay_ms})
        return self._checar_envio(data, "/send/text")

    def send_image(self, group_id: str, image_url: str, caption: str, delay_ms: int = 1500):
        data = self._request("POST", "/send/media", json={
            "number": group_id, "type": "image", "file": image_url,
            "text": caption, "delay": delay_ms})
        return self._checar_envio(data, "/send/media")

    def send_image_bytes(self, group_id: str, data_b64: str, caption: str,
                         mimetype: str = "image/jpeg", delay_ms: int = 1500):
        """Envia a foto embutida (base64): nao depende de a Uazapi conseguir baixar a URL."""
        data = self._request("POST", "/send/media", json={
            "number": group_id, "type": "image", "file": data_b64,
            "mimetype": mimetype, "text": caption, "delay": delay_ms})
        return self._checar_envio(data, "/send/media")
