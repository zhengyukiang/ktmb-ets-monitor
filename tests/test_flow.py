import json
import os
import sys
import tempfile
import threading
from pathlib import Path

os.environ.pop("STATE_GIST_ID", None)
os.environ.pop("STATE_GIST_TOKEN", None)

import monitor  # noqa: E402
from ktmb_client import TrainOption  # noqa: E402

LANGS = ("zh", "en", "ms", "ja")
fails = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


tmp = Path(tempfile.mkdtemp()) / "watchlist.json"
store = monitor.WatchlistStore(tmp, {"TELEGRAM_CHAT_ID": "100"})
store.ensure_user("100", "Admin", "", "zh")
store.ensure_user("200", "Friend", "", "ms")
check(store.get_lang("200") == "ms", "tg language_code 'ms' auto-detected as ms")
store.ensure_user("300", "Sato", "", "ja")
check(store.get_lang("300") == "ja", "tg language_code 'ja' auto-detected as ja")

t_admin = store.add_task("100", "SEREMBAN", "KEMPAS BARU", "2027-02-10", "00:00", "18:00", 1)
t_friend = store.add_task("200", "KULAI", "IPOH", "2027-02-03", "00:00", "23:59", 1)

bot = monitor.TelegramBotController("x", store, monitor.StationCatalogCache(), "", True, threading.Event())
sent = []
bot.send_message = lambda text, chat_id, reply_markup=None: (sent.append((chat_id, text, reply_markup)), True)[1]

# 1) menus and alert keyboards in all 4 languages
for lang in LANGS:
    store.set_lang("200", lang)
    sent.clear()
    bot.send_menu("200")
    check(len(sent) == 1 and sent[0][1].strip() != "", f"menu renders in {lang}")
    kb = bot.alert_keyboard("200", t_friend.id)
    cbs = [b["callback_data"] for row in kb["inline_keyboard"] for b in row]
    check(cbs == [f"ack:{t_friend.id}", f"resume_task:{t_friend.id}", f"del_alert:{t_friend.id}", "cmd:menu"], f"alert keyboard 3 buttons + menu ({lang})")
    texts = [b["text"] for row in kb["inline_keyboard"] for b in row]
    check(len(set(texts)) == len(texts) and all(texts), f"alert button labels distinct/non-empty ({lang}): {texts[:3]}")
    train = TrainOption("9523", "Platinum", "09:18", "12:10", "2h 52m", 3, "MYR 78.00")
    html = monitor.format_alert_message(t_friend, [train], lang, {"9523"})
    check("9523" in html and "{" not in html, f"alert message formats ({lang})")
    html2 = monitor.format_new_schedule_message(t_friend, [train], lang)
    check("9523" in html2 and "{" not in html2, f"new-schedule message formats ({lang})")

# 2) language picker has 4 languages
kb = bot.language_picker_keyboard()
cbs = [b["callback_data"] for row in kb["inline_keyboard"] for b in row]
check(cbs == ["setlang:zh", "setlang:en", "setlang:ms", "setlang:ja"], "language picker offers 4 languages")

# 3) switching language by callback and /lang command
for lang in ("ms", "ja", "en", "zh"):
    bot._handle_callback_data("200", f"setlang:{lang}")
    check(store.get_lang("200") == lang, f"setlang callback -> {lang}")
bot._handle_text_message("200", "/lang bm")
check(store.get_lang("200") == "ms", "/lang bm -> ms")
bot._handle_text_message("200", "/lang 日本語")
check(store.get_lang("200") == "ja", "/lang 日本語 -> ja")
store.set_lang("200", "ms")

# 4) OK, noted -> pauses only that task
active_ids = {t.id for t in store.list_all_active_tasks()}
check({t_admin.id, t_friend.id} <= active_ids, "both tasks active before ack")
sent.clear()
bot._handle_callback_data("200", f"ack:{t_friend.id}")
check(not store.get_task_by_id("200", t_friend.id).enabled, "ack pauses the task")
active_ids = {t.id for t in store.list_all_active_tasks()}
check(t_friend.id not in active_ids and t_admin.id in active_ids, "paused task leaves patrol; other user's task unaffected")
cbs = [b["callback_data"] for row in sent[-1][2]["inline_keyboard"] for b in row]
check(f"resume_task:{t_friend.id}" in cbs and f"del_alert:{t_friend.id}" in cbs and f"ack:{t_friend.id}" not in cbs,
      "after ack: Continue + Delete offered, no second ack")
check("Tugasan" in sent[-1][1] or "tugasan" in sent[-1][1], "ack reply is in Bahasa Malaysia for ms user")

# 5) Continue monitoring
store.get_task_by_id("200", t_friend.id).last_notified_sig = "stale"
bot._handle_callback_data("200", f"resume_task:{t_friend.id}")
check(store.get_task_by_id("200", t_friend.id).enabled, "continue re-enables the task")
check(t_friend.id in {t.id for t in store.list_all_active_tasks()}, "re-enabled task back in patrol")
# pressing continue on an already-active task only restarts the reminder cooldown
t = store.get_task_by_id("200", t_friend.id)
t.last_notified_sig = "keep"
bot._handle_callback_data("200", f"resume_task:{t_friend.id}")
check(t.enabled and t.last_notified_sig == "keep" and t.last_notified_ts > 0, "continue on active task keeps signature, resets cooldown")

# 6) isolation: another user cannot ack/delete someone else's task
bot._handle_callback_data("300", f"ack:{t_friend.id}")
check(store.get_task_by_id("200", t_friend.id).enabled, "other user cannot pause my task")
bot._handle_callback_data("300", f"del_alert:{t_friend.id}")
check(store.get_task_by_id("200", t_friend.id) is not None, "other user cannot delete my task")

# 7) Delete task
sent.clear()
bot._handle_callback_data("200", f"del_alert:{t_friend.id}")
check(store.get_task_by_id("200", t_friend.id) is None, "delete removes the task")
bot._handle_callback_data("200", f"del_alert:{t_friend.id}")
check("tidak dijumpai" in sent[-1][1], "deleting twice says not found (ms)")
bot._handle_callback_data("200", "ack:999")

# 8) persistence includes lang
raw = json.loads(tmp.read_text(encoding="utf-8"))
check(raw["users"]["200"]["lang"] == "ms" and raw["users"]["300"]["lang"] == "ja", "languages persisted in watchlist.json")
store2 = monitor.WatchlistStore(tmp, {"TELEGRAM_CHAT_ID": "100"})
check(store2.get_lang("300") == "ja", "reload keeps ja")

# 9) admin panel & admin view-all-tasks
store.set_lang("100", "ja")
sent.clear()
bot.send_admin_panel("100")
check(len(sent) == 1, "admin panel renders when admin language is ja")
sent.clear()
bot._handle_callback_data("100", "adm:tasks")
check(len(sent) == 1 and "SEREMBAN" in sent[0][1] and "2027-02-10" in sent[0][1], "admin can view all users' task details")
sent.clear()
bot._handle_callback_data("300", "adm:tasks")
check(len(sent) == 0, "non-admin cannot view all users' task details")

print("\nFAILED: %d" % len(fails) if fails else "\nALL FLOW TESTS PASSED")
sys.exit(1 if fails else 0)
