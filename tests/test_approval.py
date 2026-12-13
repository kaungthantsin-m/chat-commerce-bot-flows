from datetime import timedelta

from conftest import last, say, staff, tap

from bot import channels, db, media
from bot.flows import approval

A = "fb:1000000001"


def new_card():
    return approval.submit("new", A, "demo_user", "secret12", "S1", 30, 1000, "https://cdn.example.com/r.jpg")


def test_only_the_staff_chat_can_approve():
    new_card()
    assert staff("a:1", chat="-999")["err"] == "unauthorized"
    assert db.one("SELECT status FROM approvals")["status"] == "pending"
    assert not media.server.find_user("demo_user")


def test_a_double_tap_or_redelivery_does_the_work_once():
    new_card()
    assert staff("a:1")["status"] == "approved"
    assert staff("a:1")["duplicate"]                      # same message, same person, same button
    assert staff("a:1", who=8)["already"] == "approved"   # a second staff member
    assert sum("ready" in m["text"] for m in channels.OUTBOX) == 1


def test_approve_at_the_duration_the_money_buys():
    new_card()
    staff("ad:1:90")
    row = db.one("SELECT days, amount, status FROM approvals")
    assert (row["days"], row["amount"], row["status"]) == (90, 2800, "approved")
    end = db.parse(db.one("SELECT end_at FROM accounts")["end_at"])
    assert timedelta(days=89) < end - db.now() <= timedelta(days=90)


def test_reject_with_a_reason_and_undo_it():
    new_card()
    staff("r:1:amt")
    assert "amount" in last(A)
    assert channels.CARDS[1]["keyboard"][0][0]["callback_data"] == "undo:1"
    staff("undo:1")
    assert db.one("SELECT status FROM approvals")["status"] == "pending"
    staff("a:1", who=9)
    assert db.one("SELECT status FROM approvals")["status"] == "approved"


def test_not_a_payment_voids_without_telling_the_customer():
    new_card()
    staff("np:1")
    assert db.one("SELECT status FROM approvals")["status"] == "superseded"
    assert channels.sent_to(A) == []


def test_a_name_taken_on_the_server_fails_the_card_not_the_customer():
    media.server.create_user("demo_user", "other")
    new_card()
    assert staff("a:1")["status"] == "failed"
    assert channels.sent_to(A) == [] and "FAILED" in channels.CARDS[1]["text"]


def test_renewal_extends_from_the_later_of_end_and_now():
    future = db.iso(db.now() + timedelta(days=10))
    db.run("INSERT INTO accounts VALUES ('demo_user', ?, 'S1', ?, 'mid1')", (A, future))
    tap(A, "RENEW_ACCOUNT"); say(A, "30"); say(A, image="https://cdn.example.com/r.jpg"); tap(A, "CONFIRM")
    staff("a:1")
    end = db.parse(db.one("SELECT end_at FROM accounts")["end_at"])
    assert timedelta(days=39) < end - db.now() <= timedelta(days=40)   # 10 days left + 30, none lost
    assert "renewed" in last(A)


def test_a_chat_only_renews_its_own_accounts():
    db.run("INSERT INTO accounts VALUES ('someone', 'fb:1000000002', 'S1', ?, 'mid2')", (db.iso(),))
    tap(A, "RENEW_ACCOUNT")
    assert "can't find an account" in last(A)
    say(A, "PICK::someone")
    assert db.one("SELECT count(*) AS n FROM approvals")["n"] == 0
