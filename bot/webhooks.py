"""HTTP entry points. Messenger webhooks are verified by their HMAC signature, Telegram ones by the secret token
Telegram echoes back; both fail closed when the secret is not set."""
import hashlib
import hmac
import threading

from flask import Flask, abort, request

from bot import config, db, router

app = Flask(__name__)
db.init()


def dispatch(fn, arg):
    """Answer the platform at once (it retries slow webhooks), work in the background. Synchronous under tests."""
    if app.testing:
        fn(arg)
    else:
        threading.Thread(target=fn, args=(arg,), daemon=True).start()


def verify_fb_signature(body: bytes, header: str | None) -> bool:
    if not config.FB_APP_SECRET or not header or not header.startswith("sha256="):
        return False
    return hmac.compare_digest("sha256=" + hmac.new(config.FB_APP_SECRET.encode(), body, hashlib.sha256).hexdigest(), header)


@app.get("/webhook/fb")
def fb_verify():
    if config.FB_VERIFY_TOKEN and request.args.get("hub.verify_token") == config.FB_VERIFY_TOKEN:
        return request.args.get("hub.challenge", "")
    abort(403)


@app.post("/webhook/fb")
def fb():
    if not verify_fb_signature(request.get_data(), request.headers.get("X-Hub-Signature-256")):
        abort(403)
    for entry in (request.get_json(force=True, silent=True) or {}).get("entry", []):
        for m in entry.get("messaging", []):
            m["sender"] = {"id": "fb:" + str(m.get("sender", {}).get("id"))}   # one id space for both channels
            dispatch(router.handle_event, m)
    return "ok"


@app.post("/webhook/tg")
def tg():
    if not config.TG_WEBHOOK_SECRET or not hmac.compare_digest(
            request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), config.TG_WEBHOOK_SECRET):
        abort(403)
    dispatch(router.handle_tg_update, request.get_json(silent=True) or {})
    return "ok"


@app.get("/health")
def health():
    return {"ok": True}
