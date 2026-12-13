"""Every setting comes from the environment (see .env.example). Nothing secret lives in the code."""
import os


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


DB_PATH = env("DB_PATH", "demo.db")
FB_APP_SECRET = env("FB_APP_SECRET")          # signs every Messenger webhook (X-Hub-Signature-256)
FB_VERIFY_TOKEN = env("FB_VERIFY_TOKEN")
FB_PAGE_TOKEN = env("FB_PAGE_TOKEN")
GRAPH_API = env("GRAPH_API", "https://graph.facebook.com/v21.0")
TG_BOT_TOKEN = env("TG_BOT_TOKEN")
TG_WEBHOOK_SECRET = env("TG_WEBHOOK_SECRET")  # Telegram echoes it in X-Telegram-Bot-Api-Secret-Token
TG_ADMIN_CHAT = env("TG_ADMIN_CHAT", "-100000000001")   # the staff group that gets approval cards
MEDIA_URL = env("MEDIA_URL", "https://media.example.com")  # the media server customers sign in to
MEDIA_API_KEY = env("MEDIA_API_KEY")
LIVE = bool(FB_PAGE_TOKEN or TG_BOT_TOKEN)    # no tokens = mock mode: nothing leaves the machine

# Demo price table (made-up numbers): plan -> {days: kyat}
PRICES = {"S1": {30: 1000, 90: 2800, 180: 5400}, "D1": {30: 2000, 90: 5600, 180: 10800}}
PLAN_NAMES = {"S1": "1 device", "D1": "2 devices + downloads"}
UNDO_WINDOW_MIN = 10                          # a rejected card can be undone for this long
