"""Customer-facing copy in one place. The production bot writes Burmese; this demo keeps short English with the
Burmese chip labels customers actually tap. Prices only ever come from config.PRICES."""
from bot import config

WELCOME = "Mingalaba! What would you like to do?"
MENU = [{"title": "🛒 Buy", "payload": "BUY_ACCOUNT"}, {"title": "🔁 Renew", "payload": "RENEW_ACCOUNT"},
        {"title": "📺 TV sign-in code", "payload": "QC_START"}]
MENU_CHIPS = [{"title": "အကောင့်စစ်မယ်", "payload": "CHECK_ACCOUNT"}]

DEVICE_PROMPT = "Which device will you watch on?"
DEVICES = {"DEV_ANDROID": "Android phone", "DEV_ANDROIDTV": "Android TV", "DEV_IPHONE": "iPhone", "DEV_PC": "Computer"}
INSTALL_HINT = "Install the app on your {device} first; the link and a short video come with your account."
PLAN_PROMPT = "Pick a plan:\n" + "\n".join(f"• {p}: {n}" for p, n in config.PLAN_NAMES.items())
DURATION_PROMPT = "How long? ({plan})"
PAY_INFO = "Pay {amount:,} Ks to the shop's account (MMQR or bank transfer), then send the receipt screenshot here."
SCREENSHOT_NEEDED = "Please send the payment receipt as a picture."
USERNAME_PROMPT = "Choose a username (letters and numbers, no spaces). You can also send 'username / password'."
USERNAME_INVALID = "That can't be a username: 3-20 letters or numbers, no spaces."
USERNAME_TAKEN = "'{u}' is taken. Please choose another one."
USERNAME_JOIN_OFFER = "Usernames have no spaces. Use '{u}'?"
PASSWORD_PROMPT = "Now a password for {u} (at least 4 characters)."
PASSWORD_INVALID = "The password needs at least 4 characters and no spaces."
CONFIRM = "Please check:\n👤 {u}\n📦 {plan} · {days} days · {amount:,} Ks\nAll correct?"
CONFIRM_CHIPS = [{"title": "✅ မှန်တယ်", "payload": "CONFIRM"}, {"title": "❌ ပြင်မယ်", "payload": "CANCEL"}]
SUBMITTED = "Thank you! Staff are checking your payment; your account comes here in a few minutes."
NO_ACCOUNT = "We can't find an account for this chat. Would you like to buy one?"
PICK_ACCOUNT = "Which account?"
ACCOUNTS = "Your accounts:\n{lines}"

CREDENTIALS = "✅ Your account is ready!\n🌐 Server: {url}\n👤 {u}\n🔑 {p}\n📅 Until {end}"
RENEWED = "✅ {u} is renewed until {end}. Thank you!"
REJECTED = {"amt": "The amount on the receipt doesn't match the order. Please check and send the right receipt.",
            "slip": "We couldn't verify this receipt. Please send a clear picture of the transfer receipt.",
            "": "We couldn't confirm this payment. Please send the receipt again."}

QC_ASK_CODE = "Open the app on the TV, choose 'Quick Connect', and type the 6 digits it shows here."
QC_WHICH = "Which account should the TV sign in to?"
QC_OK = "📺 Done! The TV is signed in to {u}."
QC_NOT_FOUND = "That code has expired. Press Quick Connect on the TV again and send the new code."
QC_SESSION_CAP = "{u} is already in use on its maximum number of devices. Sign out on another device first."
QC_REFUSED = "The TV didn't accept the code. Send the new code from the TV screen again."
