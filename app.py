"""WSGI application. Run behind HTTPS. See SETUP.md."""
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
HTML = (ROOT / "index.html").read_text()
FALLBACK = re.search(r'class="join-link subscribe-btn"\s+href="([^"]+)"', HTML)[1]
env = os.environ
CHANNEL = env["CHANNEL_ID"]
DB = env["DATABASE_PATH"]
TOKEN = env["BOT_TOKEN"]
SECRET = env["WEBHOOK_SECRET"]
KEY = env["MEMBER_HASH_KEY"].encode()
GRAPH = env["META_GRAPH_VERSION"]
if not re.fullmatch(r'v\d+\.\d+', GRAPH):
    raise ValueError("Set META_GRAPH_VERSION to a supported version such as vNN.N")

def database():
    db = sqlite3.connect(DB, timeout=15)
    db.execute("CREATE TABLE IF NOT EXISTS invites (link TEXT PRIMARY KEY, expires INTEGER, fbp TEXT, fbc TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS leads (member TEXT PRIMARY KEY, event TEXT UNIQUE, sent INTEGER DEFAULT 0)")
    return db

def post(url, payload, headers=None):
    data = json.dumps(payload).encode()
    req = Request(url, data, {"Content-Type": "application/json", **(headers or {})})
    with urlopen(req, timeout=8) as response:
        return json.load(response)

def make_link(db, request):
    now = int(time.time())
    cookies = SimpleCookie()
    cookies.load(request.get("HTTP_COOKIE", ""))
    def value(name):
        return cookies[name].value[:512] if name in cookies else ""
    fbc = value("_fbc")
    click = parse_qs(request.get("QUERY_STRING", "")).get("fbclid", [""])[0]
    if re.fullmatch(r"[A-Za-z0-9_-]{1,450}", click) and not fbc.endswith("." + click):
        fbc = f"fb.1.{now * 1000}.{click}"
    expires = now + 3600
    result = post(f"https://api.telegram.org/bot{TOKEN}/createChatInviteLink",
                  {"chat_id": CHANNEL, "expire_date": expires, "member_limit": 1})
    link = result["result"]["invite_link"]
    with db:
        db.execute("DELETE FROM invites WHERE expires < ?", (now - 86400,))
        db.execute("INSERT INTO invites VALUES (?, ?, ?, ?)", (link, expires, value("_fbp"), fbc))
    return link

def active(member):
    return member["status"] in ("member", "creator", "administrator") or (
        member["status"] == "restricted" and member.get("is_member") is True)

def confirmed_join(db, update):
    change = update.get("chat_member")
    if not change or str(change["chat"]["id"]) != CHANNEL:
        return
    old, new = change["old_chat_member"], change["new_chat_member"]
    if active(old) or not active(new) or new["user"].get("is_bot"):
        return
    link = (change.get("invite_link") or {}).get("invite_link", "")
    match = db.execute("SELECT fbp,fbc FROM invites WHERE link=?", (link,)).fetchone()
    if not match:
        return
    member = hmac.new(KEY, f'{CHANNEL}/{new["user"]["id"]}'.encode(), hashlib.sha256).hexdigest()
    event = f'tg-{update["update_id"]}'
    with db:
        db.execute("INSERT OR IGNORE INTO leads(member,event) VALUES (?,?)", (member, event))
    saved, sent = db.execute("SELECT event,sent FROM leads WHERE member=?", (member,)).fetchone()
    if sent or saved != event:
        return
    user = {"external_id": member}
    user.update({k: v for k, v in zip(("fbp","fbc"), match) if v})
    payload = {"data": [{"event_name":"Lead", "event_time":change["date"], "event_id":event,
                          "action_source":"other", "user_data":user}]}
    if env.get("META_TEST_EVENT_CODE"):
        payload["test_event_code"] = env["META_TEST_EVENT_CODE"]
    result = post(f'https://graph.facebook.com/{GRAPH}/{env["PIXEL_ID"]}/events', payload,
                  {"Authorization": 'Bearer ' + env["META_ACCESS_TOKEN"]})
    if result.get("events_received") != 1:
        raise RuntimeError("Meta did not acknowledge the event")
    with db:
        db.execute("UPDATE leads SET sent=1 WHERE event=?", (event,))

def application(request, start):
    method, path = request["REQUEST_METHOD"], request["PATH_INFO"]
    db = None
    def reply(status, body="", headers=()):
        start(status, [("Cache-Control", "no-store"), *headers])
        return [body.encode()]
    try:
        if method == "GET" and path == "/":
            click = parse_qs(request.get("QUERY_STRING","")).get("fbclid", [""])[0]
            dest = "/join" + ("?" + urlencode({"fbclid":click}) if re.fullmatch(r"[A-Za-z0-9_-]{1,450}", click) else "")
            return reply("200 OK", HTML.replace(FALLBACK, dest), [("Content-Type","text/html; charset=utf-8")])
        if method == "GET" and path == "/join":
            try:
                db = database()
                link = make_link(db, request)
            except Exception:
                logging.error("Tracked invite unavailable. Using original channel link.")
                link = FALLBACK
            return reply("302 Found", headers=[("Location",link)])
        if method == "POST" and path == "/telegram":
            if not secrets.compare_digest(request.get("HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN",""), SECRET):
                return reply("403 Forbidden")
            size = int(request.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= 1000000:
                return reply("400 Bad Request")
            update = json.loads(request["wsgi.input"].read(size))
            db = database()
            confirmed_join(db, update)
            return reply("200 OK", "ok")
        return reply("404 Not Found")
    except Exception as error:
        logging.error("Request failed (%s)", type(error).__name__)
        return reply("503 Service Unavailable")
    finally:
        if db is not None:
            db.close()

if __name__ == "__main__":
    result = post(f"https://api.telegram.org/bot{TOKEN}/setWebhook",
                  {"url":env["PUBLIC_URL"].rstrip("/") + "/telegram",
                   "secret_token":SECRET, "allowed_updates":["chat_member"]})
    print("Webhook registered" if result.get("ok") else "Registration failed")
