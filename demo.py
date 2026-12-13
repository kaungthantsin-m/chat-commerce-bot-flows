"""Offline walkthrough: a customer buys on Messenger, staff approve on Telegram, the TV signs in with Quick Connect,
the customer renews. Mock mode: nothing leaves the machine."""
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "demo.db")
from bot import channels, db, media, router  # noqa: E402

db.init()
SID = "fb:1000000001"
seen = 0


def show():
    global seen
    for m in channels.OUTBOX[seen:]:
        extra = " | ".join(c["title"] for c in m["chips"] + m["buttons"])
        print(f"   bot> {m['text']}" + (f"\n        [{extra}]" if extra else ""))
    seen = len(channels.OUTBOX)


def say(text="", image=None, tap=None):
    print(f"👤 {tap and '(taps) ' + tap or text or '(sends a picture)'}")
    m = {"sender": {"id": SID}, "message": {"mid": os.urandom(4).hex(), "text": text}}
    if image:
        m["message"]["attachments"] = [{"type": "image", "payload": {"url": image}}]
    if tap:
        m = {"sender": {"id": SID}, "postback": {"payload": tap}}
    router.handle_event(m)
    show()


def staff(data, card=1):
    print(f"🧑‍💼 staff taps {data}")
    r = router.handle_tg_update({"callback_query": {"id": data, "data": data, "from": {"id": 7},
                                                    "message": {"message_id": card, "chat": {"id": "-100000000001"}}}})
    print(f"   card> {channels.CARDS[card]['text'].splitlines()[0]}  ({r.get('status')})")
    show()


say("ဝယ်မယ်")
say(tap="DEV_ANDROIDTV")
say("S1")
say("90")
say(image="https://cdn.example.com/receipt.jpg")
say("Aung Min Thu")
say("AungMinThu / secret12")
say(tap="CONFIRM")
print(f"   card> {channels.CARDS[1]['text']}")
staff("a:1")
media.server.codes.add("628973")
say("tv code 628973")
say("ဆက်ယူမယ်")
say("30")
say(image="https://cdn.example.com/receipt-2.jpg")
say(tap="CONFIRM")
staff("a:2", card=2)
