import html
import json
import os
import time
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHANNEL_ID = os.environ.get("CHANNEL_ID", "@crexxline").strip()
API_URL = os.environ["API_URL"].strip()
PINNED_MSG_ID = os.environ.get("PINNED_MSG_ID", "").strip()
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "30"))

STATE_FILE = "last_state.json"
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


def load_state():
  if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as f:
      return json.load(f)
  return {}


def save_state(state):
  with open(STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(state, f)


def tg_post(method, payload):
  r = requests.post(f"{BASE_URL}/{method}", json=payload, timeout=15)
  r.raise_for_status()
  data = r.json()
  if not data.get("ok"):
    raise RuntimeError(f"Telegram error: {data}")
  return data["result"]


def send_message(text):
  return tg_post(
      "sendMessage",
      {
          "chat_id": CHANNEL_ID,
          "text": text,
          "parse_mode": "HTML",
          "disable_web_page_preview": True,
      },
  )


def edit_pinned(text):
  if not PINNED_MSG_ID:
    return
  tg_post(
      "editMessageText",
      {
          "chat_id": CHANNEL_ID,
          "message_id": int(PINNED_MSG_ID),
          "text": text,
          "parse_mode": "HTML",
          "disable_web_page_preview": True,
      },
  )


def fetch_match():
  r = requests.get(API_URL, timeout=15)
  r.raise_for_status()
  raw = r.json()
  if raw.get("status") != "success":
    raise RuntimeError(f"Cricket API error: {raw.get('reason', 'unknown')}")

  live = [m for m in raw.get("data") or []
          if m.get("matchStarted") and not m.get("matchEnded")]
  print("Live matches:", [x.get("name") for x in live])
  wanted = os.environ.get("MATCH_NAME", "").strip().lower()
  if wanted:
    names = [n.strip() for n in wanted.split(",") if n.strip()]
    live = [x for x in live
            if any(n in str(x.get("name", "")).lower() for n in names)]
  if not live:
    print("No matching live match right now.")
  m = live[0] if live else {}
  score = " | ".join(
      f"{i.get('inning')}: {i.get('r')}/{i.get('w')} ({i.get('o')} ov)"
      for i in m.get("score") or [])
  fields = {
      "match": str(m.get("name", "")),
      "score": score,
      "status": str(m.get("status", "")),
  }
  return {k: html.escape(v) for k, v in fields.items()}


def redact(exc):
  return str(exc).replace(BOT_TOKEN, "***").replace(API_URL, "***")


def check(state):
  cur = fetch_match()
  fp = f"{cur['match']}|{cur['score']}|{cur['status']}"

  if cur["score"] and fp != state.get("fingerprint"):
    board = (
        f"🏏 <b>{cur['match']}</b>\n"
        f"📊 <b>{cur['score']}</b>\n"
        f"ℹ️ {cur['status']}"
    )
    edit_pinned(board)

    # Send a new message only on notable changes to avoid spam/rate limits
    if fp != state.get("last_alert_fp"):
      send_message(board)
      state["last_alert_fp"] = fp

    state["fingerprint"] = fp
    save_state(state)


def main():
  state = load_state()

  # Optional one-time startup check (remove after confirming)
  if os.environ.get("SEND_STARTUP_PING") == "1" and not state.get("pinged"):
    msg = send_message("🟢 <b>@Crexlinebot</b> connected to @crexxline.")
    state["pinged"] = True
    state["last_msg_id"] = msg["message_id"]
    save_state(state)

  if os.environ.get("RUN_ONCE") == "1":
    check(state)
    return

  while True:
    try:
      check(state)
    except Exception as exc:
      print("Loop error:", redact(exc))
    time.sleep(POLL_SECONDS)

if __name__ == "__main__":
  try:
    main()
  except Exception as exc:
    raise SystemExit(f"Error: {redact(exc)}")
