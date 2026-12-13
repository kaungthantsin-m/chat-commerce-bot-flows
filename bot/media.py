"""The media server's user API (Jellyfin-compatible): create a user, find one, authorise a Quick Connect code.
Live mode calls the HTTP API; mock mode keeps users and pending TV codes in memory (FAKE)."""
import uuid

import requests

from bot import config


class FakeMediaServer:
    def __init__(self):
        self.users = {}        # name.lower() -> {"Id", "Name", "Password", "sessions"}
        self.codes = set()     # Quick Connect codes a TV is showing right now
        self.session_cap = 1

    def find_user(self, name):
        return self.users.get(name.lower())

    def create_user(self, name, password):
        if self.find_user(name):
            return None
        u = self.users[name.lower()] = {"Id": uuid.uuid4().hex, "Name": name, "Password": password, "sessions": 0}
        return u

    def qc_authorize(self, code, user_id):
        u = next((u for u in self.users.values() if u["Id"] == user_id), None)
        if code not in self.codes:
            return "not_found"          # unknown or expired: the TV stopped waiting
        if not u:
            return "refused"
        if u["sessions"] >= self.session_cap:
            return "session_cap"
        self.codes.discard(code)
        u["sessions"] += 1
        return "ok"


class LiveMediaServer:
    def _req(self, method, path, **kw):
        return requests.request(method, config.MEDIA_URL + path, headers={"X-Emby-Token": config.MEDIA_API_KEY}, timeout=10, **kw)

    def find_user(self, name):
        r = self._req("GET", "/Users")
        return next((u for u in r.json() if u["Name"].lower() == name.lower()), None) if r.ok else None

    def create_user(self, name, password):
        r = self._req("POST", "/Users/New", json={"Name": name, "Password": password})
        return r.json() if r.ok else None

    def qc_authorize(self, code, user_id):
        """'ok' | 'not_found' (404: code unknown or expired) | 'session_cap' (403) | 'refused' | 'error'."""
        try:
            r = self._req("POST", "/QuickConnect/Authorize", params={"Code": code, "UserId": user_id})
        except requests.RequestException:
            return "error"
        if r.ok:
            return "ok" if r.text.strip().lower() == "true" else "refused"
        return {404: "not_found", 403: "session_cap"}.get(r.status_code, "refused")


server = LiveMediaServer() if config.MEDIA_API_KEY else FakeMediaServer()
