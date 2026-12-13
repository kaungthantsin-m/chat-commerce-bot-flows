"""Signing a TV in without typing a password on a remote: the TV shows a 6-digit Quick Connect code, the customer
sends it in the chat (typed, or inside a sentence), and the bot authorises it for their account. The code expires in
minutes, so a chat with several accounts picks one with a button and the code is carried along, never asked twice."""
import re

from bot import channels, db, media, state
from bot import messages as M
from bot.channels import chip
from bot.flows.renew import accounts_of

FLOW = "QC"
RE_MARKER = re.compile(r"quick\s*connect|\bq\.?c\.?\b|s[ei]rver|နံပတ်|ကုဒ်|\bcode\b", re.I)


def code_in_text(text):
    """A code typed bare, or in a short sentence that says what it is ("my server code 628973"). Deliberately narrow:
    a 6-digit run inside a longer number is not a code (payment ids, phone numbers), and two codes in one sentence are
    ambiguous, not guessed."""
    t = (text or "").strip()
    if re.fullmatch(r"\d{6}", t):
        return t
    if len(t) > 90 or not RE_MARKER.search(t):
        return None
    hits = re.findall(r"(?<!\d)(\d{6})(?!\d)", t)
    return hits[0] if len(hits) == 1 else None


def _named(accts, text):
    """The one account the customer named in the same message, else None."""
    norm = re.sub(r"[^a-z0-9]", "", (text or "").lower())
    hits = [a for a in accts if len(a["username"]) >= 4 and re.sub(r"[^a-z0-9]", "", a["username"].lower()) in norm]
    return hits[0] if len(hits) == 1 else None


def start(ctx, code=None):
    accts = accounts_of(ctx.sid)
    if not accts:
        return channels.send(ctx.sid, M.NO_ACCOUNT, chips=[chip("🛒 Buy", "BUY_ACCOUNT")])
    picked = accts[0] if len(accts) == 1 else _named(accts, ctx.text)
    if not picked:
        state.set_flow(ctx.sid, FLOW, "pick", {"code": code})
        return channels.send(ctx.sid, M.QC_WHICH, buttons=[chip(a["username"], f"PICK::{a['username']}") for a in accts])
    if code:
        return authorize(ctx.sid, picked, code)
    state.set_flow(ctx.sid, FLOW, "code", {"username": picked["username"]})
    return channels.send(ctx.sid, M.QC_ASK_CODE)


def authorize(sid, acct, code):
    result = media.server.qc_authorize(code, acct["media_id"])
    db.log(sid, "qc_authorize", {"username": acct["username"], "result": result})
    if result == "ok":
        state.clear_flow(sid)
        return channels.send(sid, M.QC_OK.format(u=acct["username"]))
    state.set_flow(sid, FLOW, "code", {"username": acct["username"]})   # the next code goes straight to this account
    return channels.send(sid, {"not_found": M.QC_NOT_FOUND, "session_cap": M.QC_SESSION_CAP}.get(result, M.QC_REFUSED).format(u=acct["username"]))


def handle(ctx, fs):
    fd, accts = fs["data"], accounts_of(ctx.sid)
    if fs["step"] == "pick":
        name = ctx.text.removeprefix("PICK::").lower()
        acct = next((a for a in accts if a["username"].lower() == name), None)
        if not acct:
            return start(ctx, fd.get("code"))
        if fd.get("code"):
            return authorize(ctx.sid, acct, fd["code"])
        state.set_flow(ctx.sid, FLOW, "code", {"username": acct["username"]})
        return channels.send(ctx.sid, M.QC_ASK_CODE)
    code = code_in_text(ctx.text)
    acct = next((a for a in accts if a["username"] == fd["username"]), None)
    if not code or not acct:
        return None   # not a code: let the router try the message as something else
    return authorize(ctx.sid, acct, code)
