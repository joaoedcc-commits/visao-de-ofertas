import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
import httpx
from modules.whatsapp.uazapi import UazapiClient, UazapiError, UazapiSemResposta

class Fake(UazapiClient):
    def __init__(self, replies):
        super().__init__(url="http://x", token="k", instance="i")
        self.calls, self.replies = [], replies
    def _request(self, method, path, json=None, params=None, timeout=60):
        self.calls.append((method, path, json, params))
        return self.replies.pop(0)

def test_state_and_groups():
    c = Fake([{"status": "connected"},
              {"groups": [{"JID": "123@g.us", "Name": "Teste"}]}])
    assert c.state() == "open"
    assert c.groups() == [{"id": "123@g.us", "nome": "Teste"}]

def test_send_image_body():
    c = Fake([{}])
    c.send_image("123@g.us", "https://img/x.jpg", "oi")
    m, path, body, _ = c.calls[0]
    assert (m, path) == ("POST", "/send/media")
    assert body["number"] == "123@g.us" and body["type"] == "image"
    assert body["file"] == "https://img/x.jpg" and body["text"] == "oi"

def test_send_image_bytes():
    c = Fake([{}])
    c.send_image_bytes("123@g.us", "BASE64", "oi", "image/jpeg")
    body = c.calls[0][2]
    assert body["file"] == "BASE64" and body["mimetype"] == "image/jpeg"

def test_resposta_com_falha_conta_como_erro():
    c = Fake([{"status": "Failed"}])
    with pytest.raises(UazapiError):
        c.send_image("g", "http://x", "oi")
    c = Fake([{"error": "boom"}])
    with pytest.raises(UazapiError):
        c.send_text("g", "oi")

def test_sem_resposta_nao_finge_sucesso(monkeypatch):
    def boom(*a, **kw):
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(httpx, "request", boom)
    c = UazapiClient(url="http://x", token="k")
    with pytest.raises(UazapiSemResposta):
        c.send_text("g", "oi")

def test_requires_key(monkeypatch):
    monkeypatch.delenv("UAZAPI_INSTANCE_TOKEN", raising=False)
    try:
        UazapiClient(token="", url="http://x")
    except UazapiError:
        return
    raise AssertionError("deveria exigir a chave")


def test_state_formato_com_dict():
    from modules.whatsapp.uazapi import UazapiClient

    class C(UazapiClient):
        def __init__(self, resp):
            super().__init__(url="http://x", token="k")
            self.resp = resp

        def _request(self, *a, **k):
            return self.resp

    assert C({"status": {"connected": True, "loggedIn": True}}).state() == "open"
    assert C({"status": {"connected": False, "loggedIn": False}}).state() == "desconectado"
    assert C({"status": "connected"}).state() == "open"
