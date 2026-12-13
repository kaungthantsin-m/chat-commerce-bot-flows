"""Buying a new account, one step per message:
device -> plan -> duration -> screenshot (the receipt) -> username -> password -> confirm -> a staff approval card.
Every step validates what the customer typed, re-asks on nonsense, and writes the next step to the flows table."""
import re

from bot import channels, config, db, media, state
from bot import messages as M
from bot.channels import chip
from bot.flows import approval

FLOW = "BUY"
STEPS = ["device", "plan", "duration", "screenshot", "username", "password", "confirm"]
RE_USERNAME = re.compile(r"^[A-Za-z0-9@._-]{3,20}$")
RE_PASSWORD = re.compile(r"^\S{4,32}$")
RE_CONFIRM = re.compile(r"^(confirm|yes|ok|✅|မှန်|ဟုတ်)", re.I)
RE_CANCEL = re.compile(r"^(cancel|no|❌|ပြင်|မှား)", re.I)
RE_PASS_LABEL = re.compile(r"(?im)^[\W_]*(my\s*)?(pw|pwd|pass\s*word|password|pass)\b")
CRED_WORDS = re.compile(r"(?i)\b(user\s*name|username|user|name|password|pass|pw)\b\s*[:=-]?\s*")


def start(ctx):
    state.set_flow(ctx.sid, FLOW, "device", {})
    channels.send(ctx.sid, M.DEVICE_PROMPT, chips=[chip(v, k) for k, v in M.DEVICES.items()])
    return True


def on_device(ctx):
    """A device button works at any moment, with or without an open buy flow."""
    fd = (state.get_flow(ctx.sid) or {}).get("data") or {}
    fd["device"] = M.DEVICES[ctx.payload]
    return _ask_plan(ctx, fd, head=M.INSTALL_HINT.format(device=fd["device"]) + "\n\n")


def _ask_plan(ctx, fd, head=""):
    state.set_flow(ctx.sid, FLOW, "plan", fd)
    channels.send(ctx.sid, head + M.PLAN_PROMPT, chips=[chip(p) for p in config.PRICES])
    return True


def _ask_duration(ctx, fd):
    state.set_flow(ctx.sid, FLOW, "duration", fd)
    chips = [chip(f"{d} days · {k:,} Ks", str(d)) for d, k in config.PRICES[fd["plan"]].items()]
    channels.send(ctx.sid, M.DURATION_PROMPT.format(plan=config.PLAN_NAMES[fd["plan"]]), chips=chips)
    return True


def _ask_username(ctx, fd):
    state.set_flow(ctx.sid, FLOW, "username", fd)
    channels.send(ctx.sid, M.USERNAME_PROMPT)
    return True


def _taken(name) -> bool:
    return bool(db.one("SELECT 1 FROM accounts WHERE username = ? COLLATE NOCASE", (name,))) or bool(media.server.find_user(name))


def _confirm(ctx, fd):
    state.set_flow(ctx.sid, FLOW, "confirm", fd)
    channels.send(ctx.sid, M.CONFIRM.format(u=fd["username"], plan=fd["plan"], days=fd["days"], amount=fd["amount"]), chips=M.CONFIRM_CHIPS)
    return True


# ── steps ──────────────────────────────────────────────────────────────────
def step_device(ctx, fd):
    key = next((k for k, v in M.DEVICES.items() if ctx.text.lower() in (k.lower(), v.lower())), None)
    if not key:
        return start(ctx)
    ctx.payload = key
    return on_device(ctx)


def step_plan(ctx, fd):
    plan = ctx.text.strip().upper()
    if plan not in config.PRICES:
        return _ask_plan(ctx, fd)
    fd["plan"] = plan
    return _ask_duration(ctx, fd)


def step_duration(ctx, fd):
    m = re.search(r"\d+", ctx.text)
    days = int(m.group()) if m else 0
    if days not in config.PRICES[fd["plan"]]:
        return _ask_duration(ctx, fd)
    fd["days"], fd["amount"] = days, config.PRICES[fd["plan"]][days]
    # the explicit pick is logged: confirm trusts it over flow data a detour may have reset
    db.log(ctx.sid, "buy_duration_picked", {"plan": fd["plan"], "days": days, "amount": fd["amount"]})
    state.set_flow(ctx.sid, FLOW, "screenshot", fd)
    channels.send(ctx.sid, M.PAY_INFO.format(amount=fd["amount"]))
    return True


def step_screenshot(ctx, fd):
    if not ctx.image:
        channels.send(ctx.sid, M.SCREENSHOT_NEEDED + "\n" + M.PAY_INFO.format(amount=fd["amount"]))
        return True
    fd["image_url"] = ctx.image
    return _ask_username(ctx, fd)


def _pair(raw):
    """'kyaw2026 / mypass123' in one message. The slash is required, so a name like 'Aung Min' is never split."""
    if "/" not in raw:
        return None
    a, _, b = raw.partition("/")
    u, p = CRED_WORDS.sub("", a).strip(), CRED_WORDS.sub("", b).strip()
    return (u, p) if RE_USERNAME.match(u) and RE_PASSWORD.match(p) else None


def step_username(ctx, fd):
    raw = ctx.text.strip()
    pair = _pair(raw)
    if pair:
        if _taken(pair[0]):
            channels.send(ctx.sid, M.USERNAME_TAKEN.format(u=pair[0]))
            return True
        fd["username"], fd["password"] = pair
        return _confirm(ctx, fd)
    # a name with spaces ("Aung Min Thu"): offer it joined, one tap, instead of a "no spaces" wall
    if re.fullmatch(r"[A-Z][a-z]*(?: [A-Z][a-z]*){1,4}", raw):
        cand = raw.replace(" ", "")[:20]
        if RE_USERNAME.match(cand) and not _taken(cand):
            channels.send(ctx.sid, M.USERNAME_JOIN_OFFER.format(u=cand), chips=[chip(cand)])
            return True
    un = CRED_WORDS.sub("", raw).strip()
    # "Password.12345" is a password with its label, never a username
    if not RE_USERNAME.match(un) or un.lower().startswith("password") or RE_PASS_LABEL.search(raw):
        channels.send(ctx.sid, M.USERNAME_INVALID)
        return True
    if _taken(un):
        channels.send(ctx.sid, M.USERNAME_TAKEN.format(u=un))
        return True
    fd["username"] = un
    state.set_flow(ctx.sid, FLOW, "password", fd)
    channels.send(ctx.sid, M.PASSWORD_PROMPT.format(u=un))
    return True


def step_password(ctx, fd):
    pw = CRED_WORDS.sub("", ctx.text).strip()
    if not RE_PASSWORD.match(pw):
        channels.send(ctx.sid, M.PASSWORD_INVALID)
        return True
    fd["password"] = pw
    return _confirm(ctx, fd)


def step_confirm(ctx, fd):
    if RE_CANCEL.search(ctx.text):
        fd = {k: v for k, v in fd.items() if k not in ("username", "password")}
        return _ask_username(ctx, fd)
    if not RE_CONFIRM.search(ctx.text):
        return _confirm(ctx, fd)
    # a detour mid-buy (menu -> help -> back) can reset the duration to a default: never submit a cheaper term than
    # the customer's own last explicit pick in this session
    at, pick = db.last_event(ctx.sid, "buy_duration_picked")
    if pick and pick["plan"] == fd["plan"] and (db.now() - at).total_seconds() < 6 * 3600:
        fd["days"], fd["amount"] = pick["days"], pick["amount"]
    state.clear_flow(ctx.sid)
    approval.submit("new", ctx.sid, fd["username"], fd["password"], fd["plan"], fd["days"], fd["amount"], fd.get("image_url"))
    channels.send(ctx.sid, M.SUBMITTED)
    return True


def step_back(ctx):
    fs = state.get_flow(ctx.sid)
    if not fs or fs["flow"] != FLOW or fs["step"] == "device":
        return start(ctx)
    prev, fd = STEPS[STEPS.index(fs["step"]) - 1], fs["data"]
    if prev == "screenshot":
        state.set_flow(ctx.sid, FLOW, "screenshot", fd)
        return channels.send(ctx.sid, M.PAY_INFO.format(amount=fd["amount"]))
    return {"device": lambda: start(ctx), "plan": lambda: _ask_plan(ctx, fd), "duration": lambda: _ask_duration(ctx, fd),
            "username": lambda: _ask_username(ctx, fd), "password": lambda: _ask_username(ctx, fd)}[prev]()


STEP_HANDLERS = {s: globals()[f"step_{s}"] for s in STEPS}


def handle(ctx, fs):
    return STEP_HANDLERS[fs["step"]](ctx, fs["data"])
