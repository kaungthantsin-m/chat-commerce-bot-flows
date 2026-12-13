"""Every incoming message, from Messenger or Telegram, comes through handle_event() and goes to exactly one handler:

  1. a redelivered webhook is dropped (message id seen before)
  2. a button tap (postback) goes to its handler by payload
  3. a quick-reply chip goes to its handler, or to the open flow as typed text
  4. an open flow gets the message as its current step's input
  5. a Quick Connect code anywhere in the text goes to Quick Connect
  6. fast rules (Burmese + English) pick a flow
  7. anything else gets the menu (production hands this branch to the AI support agent)

A step that doesn't understand its input returns None and the message falls through to the next rule, so a customer
who types "renew" in the middle of buying is not trapped in the buy flow."""
from dataclasses import dataclass

from bot import channels, intent, state
from bot import messages as M
from bot.flows import approval, buy, quick_connect, renew


@dataclass
class Ctx:
    sid: str
    text: str = ""
    payload: str = ""
    image: str | None = None


def welcome(ctx):
    state.clear_flow(ctx.sid)
    return channels.send(ctx.sid, M.WELCOME, chips=M.MENU_CHIPS, buttons=M.MENU)


POSTBACKS = {
    "GET_STARTED": welcome, "MAIN_MENU": welcome,
    "BUY_ACCOUNT": buy.start, "STEP_BACK": buy.step_back,
    "RENEW_ACCOUNT": renew.start, "CHECK_ACCOUNT": renew.check,
    "QC_START": quick_connect.start,
    **{k: buy.on_device for k in M.DEVICES},          # device buttons work with or without an open buy flow
}
FLOWS = {buy.FLOW: buy.handle, renew.FLOW: renew.handle, quick_connect.FLOW: quick_connect.handle}
INTENTS = {"BUY": buy.start, "RENEW": renew.start, "CHECK": renew.check, "QC": quick_connect.start}


def handle_event(m: dict):
    sid = m["sender"]["id"]
    msg = m.get("message") or {}
    if msg.get("is_echo") or state.is_duplicate(msg.get("mid")):
        return None
    image = next((a["payload"]["url"] for a in msg.get("attachments") or [] if a.get("type") == "image"), None)
    postback = (m.get("postback") or {}).get("payload") or (msg.get("quick_reply") or {}).get("payload") or ""
    ctx = Ctx(sid, text=postback or (msg.get("text") or "").strip(), payload=postback, image=image)
    fs = state.get_flow(sid)

    if postback in POSTBACKS:
        return POSTBACKS[postback](ctx)
    hit = None if postback else intent.classify(ctx.text, has_account=bool(renew.accounts_of(sid)))
    # typed words that ask for another flow leave the open one, except where any text is valid input
    switch = fs and hit in INTENTS and hit != fs["flow"] and fs["step"] not in ("username", "password")
    if fs and not switch and FLOWS[fs["flow"]](ctx, fs) is not None:   # a chip meant for the open step, or typed input
        return True
    code = quick_connect.code_in_text(ctx.text)
    if code:
        return quick_connect.start(ctx, code)
    if hit in INTENTS:
        return INTENTS[hit](ctx)
    if hit == "DECLINE":
        state.clear_flow(sid)
        return channels.send(sid, "No problem. We're here whenever you need us.")
    return welcome(ctx)


def handle_tg_update(update: dict):
    """Telegram in the same shape as Messenger: a staff tap goes to the approval cards, a customer tap becomes a
    postback, a message becomes a message. Telegram ids get a "tg:" prefix so the two channels never collide."""
    cq = update.get("callback_query")
    if cq:
        chat = ((cq.get("message") or {}).get("chat") or {}).get("id")
        if (cq.get("data") or "").startswith(approval.PREFIXES):
            return approval.handle_callback(update)       # checks the chat itself: a customer can't approve
        return handle_event({"sender": {"id": f"tg:{chat}"}, "postback": {"payload": cq.get("data")},
                             "message": {"mid": f"tg:cb:{cq.get('id')}"}})
    msg = update.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    if chat is None:
        return None
    photo = (msg.get("photo") or [{}])[-1].get("file_id")   # the largest size; fetched via getFile when a person looks
    return handle_event({"sender": {"id": f"tg:{chat}"}, "message": {
        "mid": f"tg:{chat}:{msg.get('message_id')}", "text": msg.get("text") or msg.get("caption") or "",
        "attachments": [{"type": "image", "payload": {"url": f"tg-file:{photo}"}}] if photo else []}})
