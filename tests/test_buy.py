from conftest import last, say, staff, tap

from bot import channels, db, media, state

A = "fb:1000000001"


def buy_to_confirm(sid=A, creds="demo_user / secret12"):
    tap(sid, "BUY_ACCOUNT")
    tap(sid, "DEV_ANDROIDTV")
    say(sid, "S1")
    say(sid, "90")
    say(sid, image="https://cdn.example.com/receipt-1.jpg")
    say(sid, creds)


def test_full_purchase_creates_the_account_after_one_staff_tap():
    buy_to_confirm()
    assert "demo_user" in last(A) and "2,800 Ks" in last(A)
    tap(A, "CONFIRM")
    assert state.get_flow(A) is None
    card = channels.CARDS[1]
    assert "demo_user" in card["text"] and card["keyboard"][0][0]["callback_data"] == "a:1"
    assert staff("a:1")["status"] == "approved"
    assert "secret12" in last(A) and "media.example.com" in last(A)
    assert media.server.find_user("demo_user")
    assert db.one("SELECT plan FROM accounts WHERE username = 'demo_user'")["plan"] == "S1"


def test_each_step_re_asks_on_nonsense():
    tap(A, "BUY_ACCOUNT")
    tap(A, "DEV_PC")
    say(A, "Z9")
    assert state.get_flow(A)["step"] == "plan"
    say(A, "S1")
    say(A, "45 days")
    assert state.get_flow(A)["step"] == "duration"
    say(A, "30")
    say(A, "here it is")                                  # text, not the receipt picture
    assert state.get_flow(A)["step"] == "screenshot"


def test_username_rules():
    tap(A, "BUY_ACCOUNT"); tap(A, "DEV_PC"); say(A, "S1"); say(A, "30"); say(A, image="https://cdn.example.com/r.jpg")
    say(A, "Password.12345")                              # a password with its label is never a username
    assert "can't be a username" in last(A)
    say(A, "Aung Min Thu")                                # a spaced name: offered joined, one tap
    assert "AungMinThu" in last(A) and channels.sent_to(A)[-1]["chips"][0]["payload"] == "AungMinThu"
    media.server.create_user("takenname", "x")
    say(A, "takenname")
    assert "taken" in last(A)
    say(A, "AungMinThu")
    say(A, "ab")                                          # too short a password
    assert state.get_flow(A)["step"] == "password"
    say(A, "goodpass")
    assert state.get_flow(A)["step"] == "confirm"


def test_cancel_at_confirm_asks_the_username_again_and_step_back_works():
    buy_to_confirm()
    tap(A, "CANCEL")
    fs = state.get_flow(A)
    assert fs["step"] == "username" and "password" not in fs["data"]
    tap(A, "STEP_BACK")
    assert state.get_flow(A)["step"] == "screenshot"


def test_confirm_never_submits_a_cheaper_term_than_the_customers_last_pick():
    buy_to_confirm()
    fs = state.get_flow(A)
    fs["data"].update(days=30, amount=1000)               # a detour reset the duration to the default
    state.set_flow(A, "BUY", "confirm", fs["data"])
    tap(A, "CONFIRM")
    assert db.one("SELECT days, amount FROM approvals")["days"] == 90


def test_typing_renew_mid_buy_leaves_the_buy_flow():
    tap(A, "BUY_ACCOUNT"); tap(A, "DEV_PC")
    say(A, "I want to renew")
    assert "can't find an account" in last(A)             # renew answered (this chat has none), not the plan step


def test_a_redelivered_webhook_is_ignored():
    from bot import router
    m = {"sender": {"id": A}, "message": {"mid": "same", "text": "hi"}}
    router.handle_event(m)
    router.handle_event(m)
    assert len(channels.sent_to(A)) == 1
