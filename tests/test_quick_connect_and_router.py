from conftest import last, say, tap

from bot import channels, db, intent, media, router, state
from bot.flows.quick_connect import code_in_text

A = "fb:1000000001"


def account(name, sid=A):
    u = media.server.create_user(name, "pw1234")
    db.run("INSERT INTO accounts VALUES (?, ?, 'S1', ?, ?)", (name, sid, db.iso(), u["Id"]))


def test_code_detection_is_narrow():
    assert code_in_text("628973") == "628973"
    assert code_in_text("my server code 628973") == "628973"
    assert code_in_text("paid, transaction 1234628973") is None      # inside a longer number
    assert code_in_text("code 111111 or 222222") is None              # two codes: ambiguous
    assert code_in_text("I paid 628973 Ks") is None                   # no marker word


def test_one_account_a_typed_code_signs_the_tv_in():
    account("demo_alpha")
    media.server.codes.add("628973")
    say(A, "628973")
    assert "signed in to demo_alpha" in last(A)


def test_several_accounts_pick_one_and_the_code_is_carried():
    account("demo_alpha"); account("demo_bravo")
    media.server.codes.add("628973")
    say(A, "tv code 628973")
    assert [b["payload"] for b in channels.sent_to(A)[-1]["buttons"]] == ["PICK::demo_alpha", "PICK::demo_bravo"]
    tap(A, "PICK::demo_bravo")
    assert "signed in to demo_bravo" in last(A)


def test_naming_the_account_in_the_same_message_skips_the_picker():
    account("demo_alpha"); account("demo_bravo")
    media.server.codes.add("628973")
    say(A, "demo_bravo server code 628973")
    assert "signed in to demo_bravo" in last(A)


def test_expired_code_and_device_limit():
    account("demo_alpha")
    say(A, "628973")
    assert "expired" in last(A) and state.get_flow(A)["step"] == "code"
    media.server.codes.add("111222")
    media.server.find_user("demo_alpha")["sessions"] = 1
    say(A, "111222")
    assert "maximum number of devices" in last(A)


def test_intent_rules():
    assert intent.classify("ဆက်မယူတော့ဘူး") == "DECLINE"            # the negation beats the take-verb
    assert intent.classify("ယူမယ်") == "BUY"
    assert intent.classify("ယူမယ်", has_account=True) == "RENEW"
    assert intent.classify("သက်တမ်းတိုးချင်လို့") == "RENEW"
    assert intent.classify("hello") is None


def test_telegram_updates_use_the_same_flows():
    router.handle_tg_update({"message": {"message_id": 5, "chat": {"id": 2000000003}, "text": "buy"}})
    assert channels.sent_to("tg:2000000003")[-1]["text"].startswith("Which device")
    router.handle_tg_update({"callback_query": {"id": "c1", "data": "DEV_PC", "message": {"chat": {"id": 2000000003}}}})
    assert state.get_flow("tg:2000000003")["step"] == "plan"


def test_anything_else_gets_the_menu():
    say(A, "hello there")
    assert [b["payload"] for b in channels.sent_to(A)[-1]["buttons"]] == ["BUY_ACCOUNT", "RENEW_ACCOUNT", "QC_START"]
