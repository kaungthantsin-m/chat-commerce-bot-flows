"""Staff approval cards on Telegram. Every paid order becomes a card in the staff group with the receipt and inline
buttons; one tap creates or extends the account and messages the customer.

Button data (64 bytes max in Telegram):  a:<id> approve · ad:<id>:<days> approve at the duration the money buys ·
r:<id>:amt / r:<id>:slip reject with a reason · np:<id> not a payment (void, customer not told) · undo:<id> undo a reject.

A tap may arrive twice (Telegram redelivers, two staff tap at once), so: only the staff chat is obeyed, every
(message, staff member, button) is claimed once by an INSERT on a unique key BEFORE any work, and the card moves
pending -> processing by compare-and-set, so exactly one tap does the money work."""
import sqlite3
from datetime import timedelta

from bot import channels, config, db, media
from bot import messages as M

PREFIXES = ("a:", "ad:", "r:", "np:", "undo:")


def _card_text(row, head=""):
    kind = "🆕 NEW" if row["kind"] == "new" else "🔁 RENEW"
    return (f"{head}{kind} #{row['id']}\n👤 {row['username']} · {row['plan']} · {row['days']} days\n"
            f"💰 {row['amount']:,} Ks\n🧾 {row['image_url'] or 'no receipt'}\n💬 {row['sender']}")


def keyboard(row):
    pid = row["id"]
    rows = [[{"text": "✅ Approve", "callback_data": f"a:{pid}"}, {"text": "🚫 Not a payment", "callback_data": f"np:{pid}"}]]
    other = [d for d in config.PRICES[row["plan"]] if d != row["days"]]
    if other:   # the receipt shows a different amount: approve at the duration it actually buys
        rows.append([{"text": f"✅ as {d} days", "callback_data": f"ad:{pid}:{d}"} for d in other])
    rows.append([{"text": "❌ Amount", "callback_data": f"r:{pid}:amt"}, {"text": "❌ Slip", "callback_data": f"r:{pid}:slip"}])
    return rows


def submit(kind, sender, username, password, plan, days, amount, image_url=None) -> int:
    pid = db.insert("""INSERT INTO approvals (kind, sender, username, password, plan, days, amount, image_url, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (kind, sender, username, password, plan, days, amount, image_url, db.iso()))
    row = db.one("SELECT * FROM approvals WHERE id = ?", (pid,))
    db.run("UPDATE approvals SET card_id = ? WHERE id = ?", (channels.card(_card_text(row), keyboard(row)), pid))
    db.log(sender, "approval_submitted", {"pid": pid, "kind": kind})
    return pid


def handle_callback(update: dict) -> dict:
    cb = update.get("callback_query") or {}
    data = cb.get("data") or ""
    if not data.startswith(PREFIXES):
        return {"ok": False, "err": "bad_data"}
    parts = data.split(":")
    action = {"a": "approve", "ad": "approve", "r": "reject", "np": "not_payment", "undo": "undo"}[parts[0]]
    try:
        pid = int(parts[1])
        retier = int(parts[2]) if parts[0] == "ad" else 0
    except (ValueError, IndexError):
        return {"ok": False, "err": "bad_pid"}
    reason = parts[2][:8] if parts[0] == "r" and len(parts) > 2 else ""
    msg, cb_id = cb.get("message") or {}, cb.get("id")
    chat_id, from_id = (msg.get("chat") or {}).get("id"), (cb.get("from") or {}).get("id")

    # AUTHZ: a forwarded or leaked card must not let anyone mint accounts
    if str(chat_id) != str(config.TG_ADMIN_CHAT):
        channels.answer(cb_id, "Not authorized")
        db.log(None, "approval_unauthorized_click", {"chat": chat_id, "pid": pid})
        return {"ok": False, "err": "unauthorized"}
    # IDEMPOTENCY: claimed before any work; a redelivered tap loses here
    try:
        db.insert("INSERT INTO handled_callbacks (idem_key, at, action) VALUES (?, ?, ?)",
                  (f"{msg.get('message_id')}:{from_id}:{data}", db.iso(), action))
    except sqlite3.IntegrityError:
        channels.answer(cb_id, "Already handled")
        return {"ok": True, "duplicate": True}
    row = db.one("SELECT * FROM approvals WHERE id = ?", (pid,))
    if not row:
        channels.answer(cb_id, "Not found")
        return {"ok": False, "err": "not_found"}

    if action == "undo":   # a reject tells the customer their payment was wrong: a slip of the thumb must be fixable
        age = (db.now() - db.parse(row["handled_at"])).total_seconds() / 60 if row["handled_at"] else 0
        if row["status"] != "rejected" or age > config.UNDO_WINDOW_MIN:
            channels.answer(cb_id, "Nothing to undo" if row["status"] != "rejected" else "Too old to undo")
            return {"ok": False, "err": "no_undo"}
        db.run("UPDATE approvals SET status = 'pending', handled_at = NULL, handled_by = NULL WHERE id = ? AND status = 'rejected'", (pid,))
        row = db.one("SELECT * FROM approvals WHERE id = ?", (pid,))
        channels.edit_card(row["card_id"], _card_text(row, "↩️ REOPENED\n"), keyboard(row))
        channels.answer(cb_id, "Reopened")
        return {"ok": True, "action": "undo"}

    # CLAIM: pending -> processing; a re-tier changes days and amount in the same statement
    if retier:
        if retier not in config.PRICES[row["plan"]]:
            channels.answer(cb_id, "Unknown duration")
            return {"ok": False, "err": "bad_retier"}
        claimed = db.run("UPDATE approvals SET status = 'processing', days = ?, amount = ? WHERE id = ? AND status = 'pending'",
                         (retier, config.PRICES[row["plan"]][retier], pid))
        row = db.one("SELECT * FROM approvals WHERE id = ?", (pid,))   # re-read: the old copy holds the old days
    else:
        claimed = db.run("UPDATE approvals SET status = 'processing' WHERE id = ? AND status = 'pending'", (pid,))
    if not claimed:
        channels.answer(cb_id, f"Already {row['status']}")
        return {"ok": True, "already": row["status"]}

    if action == "not_payment":
        status = "superseded"
        channels.edit_card(row["card_id"], _card_text(row, "🚫 VOID: not a payment. Nothing granted, customer not told.\n"))
    elif action == "reject":
        status = "rejected"
        channels.send(row["sender"], M.REJECTED.get(reason, M.REJECTED[""]))
        channels.edit_card(row["card_id"], _card_text(row, f"❌ REJECTED ({reason or 'no reason'})\n"),
                           [[{"text": "↩️ Undo", "callback_data": f"undo:{pid}"}]])
    else:
        result = do_approve(row)
        status = "approved" if result["ok"] else "failed"
        channels.edit_card(row["card_id"], _card_text(row, "✅ DONE\n" if result["ok"] else f"⚠️ FAILED: {result['err']}\n"))
    channels.answer(cb_id, {"approved": "Account ready", "failed": "Failed", "rejected": "Rejected", "superseded": "Voided"}[status])
    db.run("UPDATE approvals SET status = ?, handled_at = ?, handled_by = ? WHERE id = ? AND status = 'processing'",
           (status, db.iso(), f"telegram:{from_id}", pid))
    db.log(row["sender"], "approval_handled", {"pid": pid, "action": action, "status": status})
    return {"ok": True, "action": action, "status": status}


def do_approve(row) -> dict:
    """New: create the user on the media server, store the account, send the sign-in details.
    Renew: extend from the later of the current end and now (days already paid are never lost)."""
    if row["kind"] == "new":
        user = media.server.create_user(row["username"], row["password"])
        if not user:
            return {"ok": False, "err": "username taken on the media server"}
        end = db.iso(db.now() + timedelta(days=row["days"]))
        db.run("INSERT INTO accounts (username, sender, plan, end_at, media_id) VALUES (?, ?, ?, ?, ?)",
               (row["username"], row["sender"], row["plan"], end, user["Id"]))
        channels.send(row["sender"], M.CREDENTIALS.format(url=config.MEDIA_URL, u=row["username"], p=row["password"], end=db.mmt(end)))
        return {"ok": True}
    acct = db.one("SELECT * FROM accounts WHERE username = ?", (row["username"],))
    if not acct:
        return {"ok": False, "err": "account not found"}
    end = db.iso(max(db.parse(acct["end_at"]), db.now()) + timedelta(days=row["days"]))
    db.run("UPDATE accounts SET end_at = ?, plan = ? WHERE username = ?", (end, row["plan"], row["username"]))
    channels.send(row["sender"], M.RENEWED.format(u=row["username"], end=db.mmt(end)))
    return {"ok": True}
