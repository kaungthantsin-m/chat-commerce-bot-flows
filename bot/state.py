"""Where each chat is in a flow. Every step handler reads it, does one thing, and writes the next step."""
import json

from bot import db


def get_flow(sid):
    r = db.one("SELECT flow, step, data FROM flows WHERE sender = ?", (sid,))
    if r:
        r["data"] = json.loads(r["data"])
    return r


def set_flow(sid, flow, step, data=None):
    db.run("""INSERT INTO flows (sender, flow, step, data, updated_at) VALUES (?, ?, ?, ?, ?)
              ON CONFLICT (sender) DO UPDATE SET flow = excluded.flow, step = excluded.step,
              data = excluded.data, updated_at = excluded.updated_at""",
           (sid, flow, step, json.dumps(data or {}, ensure_ascii=False), db.iso()))


def clear_flow(sid):
    db.run("DELETE FROM flows WHERE sender = ?", (sid,))


def is_duplicate(mid) -> bool:
    """Messenger and Telegram redeliver webhooks: the first INSERT wins, every copy after it is dropped."""
    return bool(mid) and db.run("INSERT OR IGNORE INTO seen (mid, at) VALUES (?, ?)", (mid, db.iso())) == 0
