import pytest

from bot import channels, config, db, media


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    """Every test: an empty database, an empty outbox, a fresh fake media server, mock mode."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(config, "LIVE", False)
    monkeypatch.setattr(media, "server", media.FakeMediaServer())
    db.init()
    channels.OUTBOX.clear(), channels.CARDS.clear(), channels.ANSWERS.clear()
    yield


ADMIN = config.TG_ADMIN_CHAT
_n = iter(range(10**6))


def say(sid, text="", image=None):
    """A customer message, as Messenger delivers it."""
    from bot import router
    msg = {"mid": f"m{next(_n)}", "text": text}
    if image:
        msg["attachments"] = [{"type": "image", "payload": {"url": image}}]
    return router.handle_event({"sender": {"id": sid}, "message": msg})


def tap(sid, payload):
    from bot import router
    return router.handle_event({"sender": {"id": sid}, "postback": {"payload": payload}})


def staff(data, chat=None, message_id=1, who=7):
    from bot import router
    return router.handle_tg_update({"callback_query": {"id": f"cb{next(_n)}", "data": data, "from": {"id": who},
                                                       "message": {"message_id": message_id, "chat": {"id": chat or ADMIN}}}})


def last(sid):
    return channels.sent_to(sid)[-1]["text"]
