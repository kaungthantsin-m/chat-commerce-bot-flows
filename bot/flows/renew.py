"""Renewing an existing account (pick account -> duration -> receipt -> confirm -> staff card), and checking one.
A chat only ever sees its own accounts: the sender is the key, so nobody renews or reads a stranger's account."""
import re

from bot import channels, config, db, state
from bot import messages as M
from bot.channels import chip
from bot.flows import approval
from bot.flows.buy import RE_CANCEL, RE_CONFIRM

FLOW = "RENEW"


def accounts_of(sid):
    return db.all_("SELECT * FROM accounts WHERE sender = ? ORDER BY end_at", (sid,))


def check(ctx):
    accts = accounts_of(ctx.sid)
    if not accts:
        return channels.send(ctx.sid, M.NO_ACCOUNT, chips=[chip("🛒 Buy", "BUY_ACCOUNT")])
    lines = "\n".join(f"• {a['username']} ({a['plan']}) until {db.mmt(a['end_at'])}" for a in accts)
    return channels.send(ctx.sid, M.ACCOUNTS.format(lines=lines), chips=[chip("🔁 Renew", "RENEW_ACCOUNT")])


def start(ctx):
    accts = accounts_of(ctx.sid)
    if not accts:
        return channels.send(ctx.sid, M.NO_ACCOUNT, chips=[chip("🛒 Buy", "BUY_ACCOUNT")])
    if len(accts) > 1:   # several accounts: never guess which one
        state.set_flow(ctx.sid, FLOW, "pick", {})
        return channels.send(ctx.sid, M.PICK_ACCOUNT, buttons=[chip(a["username"], f"PICK::{a['username']}") for a in accts])
    return _ask_duration(ctx, {"username": accts[0]["username"], "plan": accts[0]["plan"]})


def _ask_duration(ctx, fd):
    state.set_flow(ctx.sid, FLOW, "duration", fd)
    chips = [chip(f"{d} days · {k:,} Ks", str(d)) for d, k in config.PRICES[fd["plan"]].items()]
    return channels.send(ctx.sid, M.DURATION_PROMPT.format(plan=f"{fd['username']}, {config.PLAN_NAMES[fd['plan']]}"), chips=chips)


def step_pick(ctx, fd):
    name = ctx.text.removeprefix("PICK::")
    acct = next((a for a in accounts_of(ctx.sid) if a["username"].lower() == name.lower()), None)
    return _ask_duration(ctx, {"username": acct["username"], "plan": acct["plan"]}) if acct else start(ctx)


def step_duration(ctx, fd):
    m = re.search(r"\d+", ctx.text)
    days = int(m.group()) if m else 0
    if days not in config.PRICES[fd["plan"]]:
        return _ask_duration(ctx, fd)
    fd["days"], fd["amount"] = days, config.PRICES[fd["plan"]][days]
    state.set_flow(ctx.sid, FLOW, "screenshot", fd)
    return channels.send(ctx.sid, M.PAY_INFO.format(amount=fd["amount"]))


def step_screenshot(ctx, fd):
    if not ctx.image:
        return channels.send(ctx.sid, M.SCREENSHOT_NEEDED)
    fd["image_url"] = ctx.image
    state.set_flow(ctx.sid, FLOW, "confirm", fd)
    return channels.send(ctx.sid, M.CONFIRM.format(u=fd["username"], plan=fd["plan"], days=fd["days"], amount=fd["amount"]),
                         chips=M.CONFIRM_CHIPS)


def step_confirm(ctx, fd):
    if RE_CANCEL.search(ctx.text):
        return _ask_duration(ctx, fd)
    if not RE_CONFIRM.search(ctx.text):
        return step_screenshot(type(ctx)(ctx.sid, image=fd["image_url"]), fd)
    state.clear_flow(ctx.sid)
    approval.submit("renew", ctx.sid, fd["username"], None, fd["plan"], fd["days"], fd["amount"], fd["image_url"])
    return channels.send(ctx.sid, M.SUBMITTED)


STEPS = {"pick": step_pick, "duration": step_duration, "screenshot": step_screenshot, "confirm": step_confirm}


def handle(ctx, fs):
    return STEPS[fs["step"]](ctx, fs["data"])
