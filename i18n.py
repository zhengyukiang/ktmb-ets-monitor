"""
中英双语文案字典 (Chinese & English i18n strings for Shiori KTMB ETS Bot)
每位用户拥有独立的 lang 设置 ('zh' | 'en')，互不影响。
"""

from __future__ import annotations

from typing import Dict

STRINGS: Dict[str, Dict[str, str]] = {
    # 主菜单按钮
    "btn_add": {
        "zh": "➕ 新增监控路线",
        "en": "➕ Add Route Watch",
    },
    "btn_replace": {
        "zh": "🔄 更换我的路线",
        "en": "🔄 Replace My Route",
    },
    "btn_list": {
        "zh": "📋 我的监控列表",
        "en": "📋 My Watchlist",
    },
    "btn_check": {
        "zh": "🔍 立即查票",
        "en": "🔍 Check Now",
    },
    "btn_pause": {
        "zh": "⏸ 暂停提醒",
        "en": "⏸ Pause Alerts",
    },
    "btn_resume": {
        "zh": "▶️ 恢复提醒",
        "en": "▶️ Resume Alerts",
    },
    "btn_lang_toggle": {
        "zh": "🌐 Language / 语言 / Bahasa / 言語",
        "en": "🌐 Language / 语言 / Bahasa / 言語",
    },
    "btn_admin": {
        "zh": "👑 朋友共享与权限管理 (管理员)",
        "en": "👑 Friends & Access Control (Admin)",
    },
    "btn_cancel": {
        "zh": "❌ 取消操作",
        "en": "❌ Cancel",
    },
    "btn_back_menu": {
        "zh": "🏠 返回主菜单",
        "en": "🏠 Main Menu",
    },

    # 时间段选择按钮
    "tw_morning": {
        "zh": "🌅 早上 (06:00-12:00)",
        "en": "🌅 Morning (06:00-12:00)",
    },
    "tw_afternoon": {
        "zh": "☀️ 下午 (12:00-18:00)",
        "en": "☀️ Afternoon (12:00-18:00)",
    },
    "tw_before_eve": {
        "zh": "🌤 傍晚前 (00:00-18:00)",
        "en": "🌤 Before 18:00 (00:00-18:00)",
    },
    "tw_night": {
        "zh": "🌙 晚间 (18:00-23:59)",
        "en": "🌙 Evening/Night (18:00-23:59)",
    },
    "tw_all": {
        "zh": "🕒 全天任意时间 (00:00-23:59)",
        "en": "🕒 Any Time / All Day (00:00-23:59)",
    },

    # 座位张数按钮
    "seat_unit": {
        "zh": "{n} 张",
        "en": "{n} Seat(s)",
    },

    # 时间显示
    "tw_fmt_all": {
        "zh": "全天 (00:00 - 23:59)",
        "en": "All Day (00:00 - 23:59)",
    },
    "tw_fmt_before": {
        "zh": "{max_t} 之前",
        "en": "Before {max_t}",
    },

    # 语言选择面板
    "lang_prompt": {
        "zh": "🌐 <b>Please choose your language / 请选择语言 / Pilih bahasa / 言語を選択してください:</b>",
        "en": "🌐 <b>Please choose your language / 请选择语言 / Pilih bahasa / 言語を選択してください:</b>",
    },
    "lang_switched": {
        "zh": "✅ 已切换为<b>华语版</b>！",
        "en": "✅ Switched to <b>English</b>!",
    },

    # 主菜单正文
    "menu_title": {
        "zh": "🚆 <b>Shiori - KTMB ETS 余票监控助手</b>",
        "en": "🚆 <b>Shiori - KTMB ETS Ticket Alert Bot</b>",
    },
    "menu_user": {
        "zh": "👤 用户：<b>{name}</b>{badge}（独立空间，互不干扰）",
        "en": "👤 User: <b>{name}</b>{badge} (Private workspace)",
    },
    "menu_status_paused": {
        "zh": "⏸ <b>你的提醒已暂停</b>",
        "en": "⏸ <b>Your alerts are paused</b>",
    },
    "menu_status_active": {
        "zh": "🟢 <b>待机盯票中</b>（已启用 {active}/{total} 个任务）",
        "en": "🟢 <b>Monitoring Active</b> ({active}/{total} tasks enabled)",
    },
    "menu_status_line": {
        "zh": "📡 状态：{status}",
        "en": "📡 Status: {status}",
    },
    "menu_tasks_header": {
        "zh": "<b>📋 你的专属监控任务：</b>",
        "en": "<b>📋 Your Watchlist:</b>",
    },
    "menu_tasks_empty": {
        "zh": "  （暂无监控任务，点击下方「➕ 新增监控路线」开始吧！）",
        "en": "  (No active watch tasks yet. Tap '➕ Add Route Watch' below to start!)",
    },
    "menu_task_item": {
        "zh": "  {icon} <b>#{id}</b> {orig} ➡️ {dest}\n      📅 <code>{date}</code> | 🕒 {tw} | 💺 ≥{seats}张",
        "en": "  {icon} <b>#{id}</b> {orig} ➡️ {dest}\n      📅 <code>{date}</code> | 🕒 {tw} | 💺 ≥{seats} seat(s)",
    },
    "menu_tips": {
        "zh": "💡 <b>小贴士：</b>\n• 点击下方按钮即可自由设置出发站、到达站、日期和时间段\n• 发现余票时只会推送到<b>你自己</b>的 Telegram 窗口\n• 发送 /lang 或点击语言按钮可随时切换 <b>华语 / English / Bahasa Melayu / 日本語</b>",
        "en": "💡 <b>Tips:</b>\n• Use the buttons below to set your departure, arrival, date & time window\n• Ticket alerts are sent privately to <b>your own</b> Telegram chat\n• Send /lang or tap the language button anytime to switch <b>English / 华语 / Bahasa Melayu / 日本語</b>",
    },

    # 任务列表管理 /list
    "list_empty": {
        "zh": "📭 你当前没有任何监控任务。\n点击下方按钮添加一个吧：",
        "en": "📭 You don't have any watch tasks yet.\nTap below to add one:",
    },
    "list_header": {
        "zh": "📋 <b>你的监控任务管理</b>（点击按钮可暂停或删除）：",
        "en": "📋 <b>Manage Your Watchlist</b> (Tap buttons to pause or delete):",
    },
    "list_state_on": {
        "zh": "监控中 ✅",
        "en": "Active ✅",
    },
    "list_state_off": {
        "zh": "已暂停 ⏸",
        "en": "Paused ⏸",
    },
    "list_btn_pause": {
        "zh": "⏸ 暂停 #{id}",
        "en": "⏸ Pause #{id}",
    },
    "list_btn_resume": {
        "zh": "▶️ 启用 #{id}",
        "en": "▶️ Enable #{id}",
    },
    "list_btn_del": {
        "zh": "🗑 删除 #{id}",
        "en": "🗑 Delete #{id}",
    },
    "list_item_line": {
        "zh": "<b>#{id}</b> [{state}] <b>{orig} ➡️ {dest}</b>\n   📅 日期: <code>{date}</code> | 🕒 时间: {tw} | 💺 ≥{seats}张",
        "en": "<b>#{id}</b> [{state}] <b>{orig} ➡️ {dest}</b>\n   📅 Date: <code>{date}</code> | 🕒 Time: {tw} | 💺 ≥{seats} seat(s)",
    },
    "task_deleted": {
        "zh": "🗑 已删除任务 #{id} ({orig} -> {dest})",
        "en": "🗑 Deleted task #{id} ({orig} -> {dest})",
    },
    "task_not_found": {
        "zh": "❌ 找不到属于你的任务 #{id}",
        "en": "❌ Task #{id} not found in your watchlist.",
    },

    # 分步添加向导 /add
    "max_tasks_reached": {
        "zh": "⚠️ 每位用户最多可同时监控 {max_n} 个任务，请先在 /list 中删除旧任务，或选择「🔄 更换我的路线」。",
        "en": "⚠️ You can monitor up to {max_n} tasks at once. Please delete old tasks in /list or tap '🔄 Replace My Route'.",
    },
    "wiz_title_add": {
        "zh": "➕ <b>新增监控任务（第 1/5 步：出发站）</b>",
        "en": "➕ <b>Add Route Watch (Step 1/5: Departure Station)</b>",
    },
    "wiz_title_replace": {
        "zh": "🔄 <b>更换你的监控路线（覆盖你之前的任务）</b>",
        "en": "🔄 <b>Replace Your Route (Replaces your previous tasks)</b>",
    },
    "wiz_step1_body": {
        "zh": "请点击选择<b>出发站 (Depart)</b>，或直接在聊天框输入任意 KTMB 车站英文名（如 <code>Seremban</code>、<code>KL Sentral</code>、<code>JB Sentral</code>）：",
        "en": "Select your <b>Departure Station</b> below, or type any KTMB station name directly (e.g. <code>Seremban</code>, <code>KL Sentral</code>, <code>JB Sentral</code>):",
    },
    "wiz_station_suggest": {
        "zh": "🤔 没找到精确匹配的「{q}」，你是指下面哪个车站？也可以重新打字输入：",
        "en": "🤔 No exact match for '{q}'. Did you mean one of these stations? (Or type again):",
    },
    "wiz_station_not_found": {
        "zh": "❌ 找不到车站「{q}」，请重新输入车站英文名（或用 <code>/stations 关键词</code> 搜索）：",
        "en": "❌ Station '{q}' not found. Please enter the English station name again (or search with <code>/stations keyword</code>):",
    },
    "wiz_step2_body": {
        "zh": "✅ 出发站：<b>{orig}</b>\n\n👉 <b>第 2/5 步：到达站 (Arrival)</b>\n请点击下方常用到达站，或直接打字输入车站英文名：",
        "en": "✅ Departure: <b>{orig}</b>\n\n👉 <b>Step 2/5: Arrival Station</b>\nSelect a popular station below, or type any KTMB station name:",
    },
    "wiz_same_station": {
        "zh": "⚠️ 到达站不能和出发站相同，请重新选择或输入到达站：",
        "en": "⚠️ Arrival station cannot be the same as departure station. Please choose another:",
    },
    "wiz_step3_body": {
        "zh": "✅ 路线：<b>{orig} ➡️ {dest}</b>\n\n👉 <b>第 3/5 步：出发日期 (Date)</b>\n请直接输入出发日期（支持 <code>2027-02-10</code> 或 <code>10/2/2027</code>）：",
        "en": "✅ Route: <b>{orig} ➡️ {dest}</b>\n\n👉 <b>Step 3/5: Departure Date</b>\nPlease type the departure date (supports <code>2027-02-10</code> or <code>10/2/2027</code>):",
    },
    "wiz_bad_date": {
        "zh": "❌ 日期格式无法识别，请输入类似 <code>2027-02-10</code> 或 <code>10/2/2027</code>：",
        "en": "❌ Invalid date format. Please enter like <code>2027-02-10</code> or <code>10/2/2027</code>:",
    },
    "wiz_step4_body": {
        "zh": "✅ 出发日期：<b>{date}</b>\n\n👉 <b>第 4/5 步：出发时间段 (Time Window)</b>\n请点击下方常用时间段按钮，或直接输入自定义时间：\n• 区间：<code>08:00-15:30</code>\n• 几点前：<code>&lt;18:00</code>\n• 几点后：<code>&gt;14:00</code>\n• 全天：<code>all</code>",
        "en": "✅ Date: <b>{date}</b>\n\n👉 <b>Step 4/5: Departure Time Window</b>\nTap a preset below, or type a custom time range:\n• Range: <code>08:00-15:30</code>\n• Before: <code>&lt;18:00</code>\n• After: <code>&gt;14:00</code>\n• All day: <code>all</code>",
    },
    "wiz_bad_time": {
        "zh": "❌ 时间格式不正确！请输入如 <code>08:00-18:00</code>、<code>&lt;18:00</code> 或 <code>all</code>：",
        "en": "❌ Invalid time format! Enter like <code>08:00-18:00</code>, <code>&lt;18:00</code>, or <code>all</code>:",
    },
    "wiz_step5_body": {
        "zh": "✅ 时间范围：<b>{t1} ~ {t2}</b>\n\n👉 <b>第 5/5 步：最少需要几张余票？</b>\n请点击下方按钮或直接输入数字（如 <code>1</code> 或 <code>2</code>）：",
        "en": "✅ Time Window: <b>{t1} ~ {t2}</b>\n\n👉 <b>Step 5/5: Minimum Seats Needed</b>\nTap a button below or type a number (e.g. <code>1</code> or <code>2</code>):",
    },
    "wiz_bad_seats": {
        "zh": "❌ 请输入大于等于 1 的整数票数（如 <code>1</code>）：",
        "en": "❌ Please enter a valid number of seats (1 or more, e.g. <code>1</code>):",
    },
    "wiz_saved": {
        "zh": "🎉 <b>监控任务保存成功！已加入后台待机轮询！</b>\n\n🆔 任务编号：<b>#{id}</b>\n📍 路线：<b>{orig} ➡️ {dest}</b>\n📅 日期：<b>{date}</b>\n🕒 时间：<b>{tw}</b>\n💺 票数：至少 <b>{seats}</b> 张\n\n正在为你立即执行首次余票扫描...",
        "en": "🎉 <b>Watch Task Saved! Background monitoring is now active!</b>\n\n🆔 Task ID: <b>#{id}</b>\n📍 Route: <b>{orig} ➡️ {dest}</b>\n📅 Date: <b>{date}</b>\n🕒 Time: <b>{tw}</b>\n💺 Min Seats: <b>{seats}</b>\n\nRunning an immediate ticket check now...",
    },
    "cancelled": {
        "zh": "已取消当前操作。",
        "en": "Operation cancelled.",
    },
    "paused_msg": {
        "zh": "⏸ 已暂停你的自动提醒（不会影响其他朋友，随时可点「▶️ 恢复提醒」继续）。",
        "en": "⏸ Your ticket alerts are now paused (won't affect other users; tap '▶️ Resume Alerts' anytime).",
    },
    "resumed_msg": {
        "zh": "▶️ 已恢复你的后台余票提醒！",
        "en": "▶️ Your background ticket alerts have been resumed!",
    },

    # 立即查票 /check
    "check_no_tasks": {
        "zh": "⚠️ 你当前没有启用中的监控任务，请先 /add 添加或 /list 启用任务。",
        "en": "⚠️ You have no active watch tasks. Use /add to create one or /list to enable.",
    },
    "check_running": {
        "zh": "🔍 正在实时查询你的 {n} 个监控任务最新余票，请稍候 3~5 秒...",
        "en": "🔍 Checking live KTMB availability for your {n} active task(s), please wait 3~5s...",
    },
    "check_card_header": {
        "zh": "📊 <b>任务 #{id} 实时车次表</b>\n📍 <b>{orig} ➡️ {dest}</b>\n📅 日期：<code>{date}</code>（时段: {tw}）\n",
        "en": "📊 <b>Live Schedule — Task #{id}</b>\n📍 <b>{orig} ➡️ {dest}</b>\n📅 Date: <code>{date}</code> (Window: {tw})\n",
    },
    "check_no_trains": {
        "zh": "⏳ 当天暂未查到任何车次（可能尚未开售）。",
        "en": "⏳ No trains found for this date yet (tickets may not be open for sale).",
    },
    "check_row": {
        "zh": "{flag} <code>{dep}->{arr}</code> | <b>{svc}-{no}</b> | 余 <b>{seats}</b>{oku} | {fare}",
        "en": "{flag} <code>{dep}->{arr}</code> | <b>{svc}-{no}</b> | <b>{seats}</b> left{oku} | {fare}",
    },
    "check_oku_tag": {
        "zh": " (排OKU)",
        "en": " (ex-OKU)",
    },
    "check_summary_found": {
        "zh": "💡 结论：目标时段内共 {in_win} 趟车，🎉 <b>其中 {avail} 趟有票！</b> <a href=\"{url}\">点此去官网购票</a>",
        "en": "💡 Result: {in_win} train(s) in your time window — 🎉 <b>{avail} train(s) AVAILABLE!</b> <a href=\"{url}\">Book on KTMB Now</a>",
    },
    "check_summary_zero": {
        "zh": "💡 结论：目标时段内共 {in_win} 趟车，目前普通余票均为 0，继续后台盯票中。",
        "en": "💡 Result: {in_win} train(s) in your time window, currently 0 regular seats left. Still watching in background.",
    },
    "check_error": {
        "zh": "⚠️ 任务 #{id} 查询出错：{err}",
        "en": "⚠️ Error checking Task #{id}: {err}",
    },

    # 余票推送报警消息
    "alert_header": {
        "zh": "🚨 <b>发现 KTMB 余票！(任务 #{id})</b>\n\n📍 <b>路线：</b>{orig} ➡️ {dest}\n📅 <b>日期：</b>{date}（{tw}）\n",
        "en": "🚨 <b>KTMB TICKETS AVAILABLE! (Task #{id})</b>\n\n📍 <b>Route:</b> {orig} ➡️ {dest}\n📅 <b>Date:</b> {date} ({tw})\n",
    },
    "alert_train_item": {
        "zh": "🚆 <b>{svc} - {no}</b>\n   🕒 {dep} → {arr}（历时 {dur}）\n   💺 余票：<b>{seats} 张</b> {oku_note}\n   💰 最低票价：{fare}",
        "en": "🚆 <b>{svc} - {no}</b>\n   🕒 {dep} → {arr} (Duration: {dur})\n   💺 Available: <b>{seats} seat(s)</b> {oku_note}\n   💰 Min Fare: {fare}",
    },
    "alert_oku_ex": {
        "zh": "（已排除 OKU 保留座）",
        "en": "(Excludes OKU reserved seats)",
    },
    "alert_oku_inc": {
        "zh": "（公开列表总余座）",
        "en": "(Public listing total seats)",
    },
    "alert_footer": {
        "zh": "🔗 <b>立即购票：</b><a href=\"{url}\">{url}</a>\n⏱ 检测时间：{ts}",
        "en": "🔗 <b>Book Now:</b> <a href=\"{url}\">{url}</a>\n⏱ Checked at: {ts}",
    },
    "alert_new_badge": {
        "zh": " 🆕<b>[新加班车!]</b>",
        "en": " 🆕<b>[NEW EXTRA TRAIN!]</b>",
    },
    "new_schedule_header": {
        "zh": "✨🚆 <b>检测到 KTMB 官方新增班次！(任务 #{id})</b>\n\n📍 <b>路线：</b>{orig} ➡️ {dest}\n📅 <b>日期：</b>{date}（在你的预设时段 {tw} 内）\n",
        "en": "✨🚆 <b>NEW KTMB TRAIN SCHEDULE DETECTED! (Task #{id})</b>\n\n📍 <b>Route:</b> {orig} ➡️ {dest}\n📅 <b>Date:</b> {date} (Within your window: {tw})\n",
    },
    "new_schedule_item": {
        "zh": "🆕 <b>{svc} - {no}</b>\n   🕒 {dep} → {arr}（历时 {dur}）\n   💺 当前状态：{seat_status}\n   💰 票价：{fare}",
        "en": "🆕 <b>{svc} - {no}</b>\n   🕒 {dep} → {arr} (Duration: {dur})\n   💺 Current Status: {seat_status}\n   💰 Fare: {fare}",
    },
    "new_schedule_seats_avail": {
        "zh": "🎉 <b>已有余票 {seats} 张！快去抢！</b>",
        "en": "🎉 <b>{seats} seat(s) AVAILABLE NOW! Book ASAP!</b>",
    },
    "new_schedule_seats_zero": {
        "zh": "⏳ 暂显示 0 张（可能是官方刚挂出加班车时刻表、即将开闸放票，已自动盯紧该新班次！）",
        "en": "⏳ Currently 0 seats (Likely newly listed Extra Train / Tren Tambahan about to open for sale — now tracking closely!)",
    },

    # 智能转车/中转推荐与一键拆分监控
    "transfer_suggest_msg": {
        "zh": (
            "🔀 <b>智能转车建议（任务 #{id}：{orig} ➡️ {dest}）</b>\n\n"
            "系统检测到 <code>{date}</code> 当天 <b>没有直达列车</b>，但可以通过 <b>{hub}</b> 轻松中转：\n"
            "  1️⃣ 第一程：<b>{orig} ➡️ {hub}</b>（当天共 {leg1_cnt} 趟车）\n"
            "  2️⃣ 第二程：<b>{hub} ➡️ {dest}</b>（当天共 {leg2_cnt} 趟车）\n\n"
            "👇 点击下方按钮，即可<b>一键自动拆分为这两段监控任务</b>（并移除无效的直达任务）："
        ),
        "en": (
            "🔀 <b>Smart Transfer Suggestion (Task #{id}: {orig} ➡️ {dest})</b>\n\n"
            "No direct trains were found on <code>{date}</code>, but a connecting route via <b>{hub}</b> is available:\n"
            "  1️⃣ Leg 1: <b>{orig} ➡️ {hub}</b> ({leg1_cnt} trains/day)\n"
            "  2️⃣ Leg 2: <b>{hub} ➡️ {dest}</b> ({leg2_cnt} trains/day)\n\n"
            "👇 Tap the button below to <b>automatically split & set up monitoring for both legs</b>:"
        ),
    },
    "transfer_btn_apply": {
        "zh": "🔀 一键拆分为 {hub} 中转双程监控",
        "en": "🔀 Auto-Watch Both Legs via {hub}",
    },
    "transfer_btn_keep": {
        "zh": "⏳ 保留原直达监控（等官方开直达）",
        "en": "⏳ Keep Direct Watch Only",
    },
    "transfer_applied_ok": {
        "zh": (
            "✅ <b>已为你自动拆分并开启双程中转监控！</b>\n\n"
            "1️⃣ 任务 <b>#{id1}</b>：<b>{orig} ➡️ {hub}</b>（{date} | {tw} | ≥{seats}张）\n"
            "2️⃣ 任务 <b>#{id2}</b>：<b>{hub} ➡️ {dest}</b>（{date} | {tw} | ≥{seats}张）\n\n"
            "后台现在正在为你同时盯紧这两段车票，任一路段有余票都会第一时间通知你！"
        ),
        "en": (
            "✅ <b>Dual-Leg Transfer Watch Activated!</b>\n\n"
            "1️⃣ Task <b>#{id1}</b>: <b>{orig} ➡️ {hub}</b> ({date} | {tw} | ≥{seats} seat(s))\n"
            "2️⃣ Task <b>#{id2}</b>: <b>{hub} ➡️ {dest}</b> ({date} | {tw} | ≥{seats} seat(s))\n\n"
            "Both legs are now being monitored simultaneously!"
        ),
    },
    "transfer_kept_msg": {
        "zh": "👌 好的，已保留原直达任务 #{id}，若日后官方加开直达班次会第一时间通知你。",
        "en": "👌 Got it! Kept direct watch Task #{id}. We'll notify you if KTMB adds a direct train.",
    },

    # 搜站与快捷指令
    "stations_help": {
        "zh": "🚉 <b>常用车站：</b>\n{sample}\n\n如需搜索其他车站，请发送：<code>/stations 关键词</code>（例如 <code>/stations perak</code>）",
        "en": "🚉 <b>Popular Stations:</b>\n{sample}\n\nTo search all stations, send: <code>/stations keyword</code> (e.g. <code>/stations perak</code>)",
    },
    "stations_none": {
        "zh": "❌ 未找到包含「{kw}」的车站。",
        "en": "❌ No stations found matching '{kw}'.",
    },
    "stations_found": {
        "zh": "🚉 找到 {n} 个匹配「<b>{kw}</b>」的 KTMB 车站：",
        "en": "🚉 Found {n} KTMB station(s) matching '<b>{kw}</b>':",
    },
    "quick_help": {
        "zh": "⚡ <b>一行快捷添加格式：</b>\n<code>/quick 出发站 -> 到达站 | 日期 | 时间范围 | 票数</code>\n\n<b>示例：</b>\n<code>/quick Seremban -> Kempas Baru | 10/2/2027 | &lt;18:00 | 1</code>",
        "en": "⚡ <b>Quick One-Line Format:</b>\n<code>/quick Origin -> Destination | Date | Time | Seats</code>\n\n<b>Example:</b>\n<code>/quick Seremban -> Kempas Baru | 10/2/2027 | &lt;18:00 | 1</code>",
    },
    "quick_bad": {
        "zh": "❌ 参数校验未通过，建议直接发送 /add 使用交互按钮一步步选择。",
        "en": "❌ Could not parse parameters. Try sending /add to use the step-by-step interactive buttons.",
    },
    "quick_ok": {
        "zh": "✅ 已快捷添加任务 <b>#{id}</b>：{orig} ➡️ {dest} ({date}, {tw}, ≥{seats}张)",
        "en": "✅ Added Task <b>#{id}</b>: {orig} ➡️ {dest} ({date}, {tw}, ≥{seats} seat(s))",
    },

    # 通报消息下方的操作按钮：知道了(暂停) / 继续监控 / 删除任务
    "alert_btn_ack": {
        "zh": "✅ 知道了 (暂停监控)",
        "en": "✅ OK, noted (Pause monitoring)",
    },
    "alert_btn_continue": {
        "zh": "▶️ 继续监控",
        "en": "▶️ Continue monitoring",
    },
    "alert_btn_delete": {
        "zh": "🗑 删除任务",
        "en": "🗑 Delete task",
    },
    "ack_paused_msg": {
        "zh": "✅ 收到！任务 <b>#{id}</b>（{orig} ➡️ {dest}）的监控已暂停，不会再重复提醒。想继续盯票或删除任务，点下方按钮：",
        "en": "✅ Noted! Monitoring for task <b>#{id}</b> ({orig} ➡️ {dest}) is paused and you won't get repeat alerts. Tap below to continue monitoring or delete the task:",
    },
    "task_resumed_msg": {
        "zh": "▶️ 已恢复任务 <b>#{id}</b>（{orig} ➡️ {dest}）的监控！",
        "en": "▶️ Monitoring resumed for task <b>#{id}</b> ({orig} ➡️ {dest})!",
    },

    # 权限与口令提示（双语同时展示，方便未知语言的新朋友）
    "invite_locked": {
        "zh": "🔒 本机器人开启了<b>朋友邀请口令保护</b> / <b>Invite Code Required</b>\n请联系主人获取口令并发送 / Send invite code:\n<code>/join 邀请口令</code>",
        "en": "🔒 <b>Invite Code Required</b> / 本机器人开启了邀请口令保护\nPlease get the code from the bot owner and send:\n<code>/join CODE</code>",
    },
    "invite_ok": {
        "zh": "🎉 口令验证通过！欢迎使用 KTMB ETS 余票监控助手！",
        "en": "🎉 Invite code verified! Welcome to the KTMB ETS Ticket Alert Bot!",
    },
}


# 合并马来语 (ms) 与日语 (ja)
from i18n_extra import JA as _JA  # noqa: E402
from i18n_extra import MS as _MS  # noqa: E402

for _k, _v in _MS.items():
    STRINGS.setdefault(_k, {})["ms"] = _v
for _k, _v in _JA.items():
    STRINGS.setdefault(_k, {})["ja"] = _v

SUPPORTED_LANGS = ("zh", "en", "ms", "ja")


def tr_text(lang: str, key: str, **kwargs: object) -> str:
    lang_code = lang if lang in SUPPORTED_LANGS else "zh"
    entry = STRINGS.get(key, {})
    template = entry.get(lang_code) or entry.get("en") or entry.get("zh") or key
    if kwargs:
        return template.format(**kwargs)
    return template
