"""Every outgoing message goes through here. Customers: Messenger Send API or Telegram sendMessage, with quick-reply
chips and buttons. Staff: approval cards in a Telegram group, with inline keyboards that are edited in place.
In mock mode (no tokens) everything lands in OUTBOX / CARDS, which the tests and demo.py read."""
import requests

from bot import config, db

OUTBOX: list[dict] = []     # {"to", "text", "chips", "buttons"}
CARDS: dict[int, dict] = {}  # staff cards by message id: {"text", "keyboard"}
ANSWERS: list[str] = []     # toasts shown to the staff member who tapped


def chip(title, payload=None):
    return {"title": title[:20], "payload": payload or title}


def send(to, text, chips=None, buttons=None):
    """chips = quick replies (vanish after a tap); buttons = postbacks that stay on the card."""
    db.log(to, "bot_reply", {"text": text[:300]})
    if not config.LIVE:
        OUTBOX.append({"to": to, "text": text, "chips": chips or [], "buttons": buttons or []})
        return True
    kind, _, chat = to.partition(":")
    if kind == "tg":
        rows = [[{"text": b["title"], "callback_data": b["payload"]}] for b in (buttons or chips or [])]
        return _tg("sendMessage", chat_id=chat, text=text, **({"reply_markup": {"inline_keyboard": rows}} if rows else {})).get("ok")
    msg = {"text": text[:2000]}
    if chips:
        msg["quick_replies"] = [{"content_type": "text", **c} for c in chips[:13]]
    if buttons:   # Messenger's button template: at most 3 buttons, text at most 640 characters
        msg = {"attachment": {"type": "template", "payload": {"template_type": "button", "text": text[:640],
               "buttons": [{"type": "postback", **b} for b in buttons[:3]]}}}
    r = requests.post(f"{config.GRAPH_API}/me/messages", params={"access_token": config.FB_PAGE_TOKEN},
                      json={"recipient": {"id": chat}, "messaging_type": "RESPONSE", "message": msg}, timeout=15)
    return r.ok


def _tg(method, **body):
    return requests.post(f"https://api.telegram.org/bot{config.TG_BOT_TOKEN}/{method}", json=body, timeout=15).json()


def card(text, keyboard) -> int:
    """Post an approval card to the staff group; returns its message id."""
    if not config.LIVE:
        mid = len(CARDS) + 1
        CARDS[mid] = {"text": text, "keyboard": keyboard}
        return mid
    return _tg("sendMessage", chat_id=config.TG_ADMIN_CHAT, text=text, reply_markup={"inline_keyboard": keyboard})["result"]["message_id"]


def edit_card(mid, text, keyboard=None):
    if not config.LIVE:
        CARDS[mid] = {"text": text, "keyboard": keyboard or []}
        return
    _tg("editMessageText", chat_id=config.TG_ADMIN_CHAT, message_id=mid, text=text,
        reply_markup={"inline_keyboard": keyboard or []})


def answer(callback_id, text):
    if not config.LIVE:
        ANSWERS.append(text)
        return
    _tg("answerCallbackQuery", callback_query_id=callback_id, text=text)


def sent_to(sid):
    return [m for m in OUTBOX if m["to"] == sid]
