import hashlib
import hmac
import json

from bot import channels, config
from bot.webhooks import app


def client(monkeypatch):
    monkeypatch.setattr(config, "FB_APP_SECRET", "test-app-secret")
    monkeypatch.setattr(config, "TG_WEBHOOK_SECRET", "test-tg-secret")
    app.testing = True
    return app.test_client()


def test_messenger_signature_is_required(monkeypatch):
    c = client(monkeypatch)
    body = json.dumps({"entry": [{"messaging": [{"sender": {"id": "1000000001"}, "message": {"mid": "x1", "text": "buy"}}]}]}).encode()
    assert c.post("/webhook/fb", data=body, headers={"X-Hub-Signature-256": "sha256=" + "0" * 64}).status_code == 403
    sig = "sha256=" + hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
    assert c.post("/webhook/fb", data=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    assert channels.sent_to("fb:1000000001")


def test_missing_secret_fails_closed(monkeypatch):
    c = client(monkeypatch)
    monkeypatch.setattr(config, "FB_APP_SECRET", "")
    monkeypatch.setattr(config, "TG_WEBHOOK_SECRET", "")
    assert c.post("/webhook/fb", data=b"{}", headers={"X-Hub-Signature-256": "sha256=x"}).status_code == 403
    assert c.post("/webhook/tg", json={}).status_code == 403


def test_telegram_secret_token(monkeypatch):
    c = client(monkeypatch)
    upd = {"message": {"message_id": 1, "chat": {"id": 2000000003}, "text": "buy"}}
    assert c.post("/webhook/tg", json=upd, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    assert c.post("/webhook/tg", json=upd, headers={"X-Telegram-Bot-Api-Secret-Token": "test-tg-secret"}).status_code == 200
    assert channels.sent_to("tg:2000000003")
