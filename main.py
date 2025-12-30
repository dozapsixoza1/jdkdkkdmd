import telebot
from telebot import types
import sqlite3
import time

# ================= CONFIG =================
BOT_TOKEN = "8318187834:AAGW5LKI5KtRBuxdmoo4_Mliy-KkNQVW6-E"
OWNER_IDS = [7504103313, 7373210072]

START_PHOTO = "https://i.imgur.com/pI7q96t.jpeg"

SUB_PRICE = 5
SUB_DAYS = 5
SUB_SECONDS = SUB_DAYS * 86400
ONLINE_TIME = 300  # 5 минут для /модеры

# ================= INIT ===================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
db = sqlite3.connect("bot.db", check_same_thread=False)
sql = db.cursor()

user_report_username = {}
user_support_temp = {}

# ================= DB =====================
sql.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    sub_until INTEGER DEFAULT 0,
    last_active INTEGER DEFAULT 0
)""")

sql.execute("""CREATE TABLE IF NOT EXISTS force_subs (
    chat_id INTEGER PRIMARY KEY,
    title TEXT
)""")

sql.execute("""CREATE TABLE IF NOT EXISTS moderators (
    user_id INTEGER PRIMARY KEY
)""")

sql.execute("""CREATE TABLE IF NOT EXISTS support_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    text TEXT,
    answered INTEGER DEFAULT 0
)""")
db.commit()

# ============ DEFAULT FORCE SUB ==========
default_force = [
    (-1002468324851, "PUNISHER SNOS"),
    (-1003434876889, "EARLY MORNING"),
    (-1003582700820, "MIRROR WORLD")
]
for cid, title in default_force:
    sql.execute("INSERT OR IGNORE INTO force_subs VALUES (?,?)", (cid, title))
db.commit()

# ================= UTILS ==================
def now(): return int(time.time())
def touch(uid):
    sql.execute(
        "INSERT INTO users (user_id,last_active) VALUES (?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET last_active=?",
        (uid, now(), now())
    )
    db.commit()

def is_owner(uid): return uid in OWNER_IDS
def is_moder(uid):
    if is_owner(uid): return True
    sql.execute("SELECT 1 FROM moderators WHERE user_id=?", (uid,))
    return sql.fetchone() is not None

def has_sub(uid):
    sql.execute("SELECT sub_until FROM users WHERE user_id=?", (uid,))
    r = sql.fetchone()
    return r and r[0] > now()

def get_status(uid):
    sql.execute("SELECT last_active FROM users WHERE user_id=?", (uid,))
    r = sql.fetchone()
    if not r: return "🔴 оффлайн"
    return "🟢 онлайн" if now() - r[0] <= ONLINE_TIME else "🔴 оффлайн"

def uname(uid):
    try:
        u = bot.get_chat(uid)
        return f"@{u.username}" if u.username else str(uid)
    except: return str(uid)

def check_force(uid):
    sql.execute("SELECT chat_id FROM force_subs")
    for (cid,) in sql.fetchall():
        try:
            m = bot.get_chat_member(cid, uid)
            if m.status in ["left", "kicked"]: return False
        except: return False
    return True

def add_sub(uid, seconds=SUB_SECONDS):
    until = now() + seconds
    sql.execute("INSERT OR REPLACE INTO users (user_id,sub_until,last_active) VALUES (?,?,?)",
                (uid, until, now()))
    db.commit()

# ================= START ==================
@bot.message_handler(commands=["start"])
def start(m):
    uid = m.from_user.id
    touch(uid)
    sql.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    db.commit()

    if not check_force(uid):
        kb = types.InlineKeyboardMarkup()
        sql.execute("SELECT chat_id,title FROM force_subs")
        for cid, title in sql.fetchall():
            kb.add(types.InlineKeyboardButton(title, url=f"https://t.me/c/{str(cid)[4:]}"))
        bot.send_photo(uid, START_PHOTO, "❌ <b>Подпишись на обязательные каналы</b>", reply_markup=kb)
        return

    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("🚨 Жалоба на пользователя", callback_data="report"))
    kb.add(types.InlineKeyboardButton("🆘 Вопрос / Репорт", callback_data="support"))
    kb.add(types.InlineKeyboardButton("💳 Купить подписку", callback_data="buy"))
    if is_owner(uid): kb.add(types.InlineKeyboardButton("⚙️ Админ панель", callback_data="admin"))
    bot.send_photo(uid, START_PHOTO, "<b>🔥 REPORT SYSTEM</b>", reply_markup=kb)

# ================= BUY ====================
@bot.callback_query_handler(func=lambda c: c.data=="buy")
def buy(c):
    bot.send_message(c.from_user.id,
        f"💳 <b>Оплата через CryptoBot</b>\nЦена: <b>{SUB_PRICE}$</b>\n"
        f"Длительность подписки: <b>{SUB_DAYS} дней</b>\nПосле оплаты подписка активируется автоматически.")

# ================= REPORT USER =================
@bot.callback_query_handler(func=lambda c: c.data=="report")
def report_user(c):
    if not has_sub(c.from_user.id):
        bot.answer_callback_query(c.id, "❌ Нужна подписка", show_alert=True)
        return
    msg = bot.send_message(c.from_user.id, "✍️ Введи @username нарушителя")
    bot.register_next_step_handler(msg, save_report_username)

def save_report_username(m):
    text = (m.text or "").strip()
    if not text.startswith("@") or len(text)<4:
        bot.send_message(m.chat.id, "❌ Неверный username")
        return
    user_report_username[m.from_user.id] = text

    kb = types.InlineKeyboardMarkup(row_width=2)
    reasons = ["🔪 Насилие","🔞 Порнография","🐾 Живодёрство","💣 Терроризм","🩸 Экстремизм"]
    for r in reasons: kb.add(types.InlineKeyboardButton(r, callback_data=f"r:{r}"))
    bot.send_message(m.chat.id,f"🚨 Жалоба на: <b>{text}</b>\nВыбери причину:",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("r:"))
def send_report(c):
    reason = c.data.split(":",1)[1]
    username = user_report_username.get(c.from_user.id)
    if not username:
        bot.answer_callback_query(c.id,"❌ Username не найден",show_alert=True)
        return
    bot.edit_message_text("📡 Отправка жалобы...\n▰▰▱▱▱", c.message.chat.id, c.message.message_id)
    time.sleep(1.5)
    bot.edit_message_text(f"✅ <b>Жалоба отправлена</b>\n👤 Нарушитель: <b>{username}</b>\n⚠️ Причина: <b>{reason}</b>",
                          c.message.chat.id,c.message.message_id)
    user_report_username.pop(c.from_user.id,None)

# ================= SUPPORT REPORT =================
@bot.callback_query_handler(func=lambda c: c.data=="support")
def support_start(c):
    msg = bot.send_message(c.from_user.id,"🆘 Опиши вопрос/проблему")
    bot.register_next_step_handler(msg,save_support_report)

def save_support_report(m):
    touch(m.from_user.id)
    sql.execute("INSERT INTO support_reports (user_id,text) VALUES (?,?)",(m.from_user.id,m.text))
    db.commit()
    rid = sql.lastrowid
    sql.execute("SELECT user_id FROM moderators")
    mods = [x[0] for x in sql.fetchall()] + OWNER_IDS
    for mid in set(mods):
        try:
            bot.send_message(mid,f"🆘 <b>Новый репорт</b>\n🆔 ID: <code>{rid}</code>\n👤 От: <code>{m.from_user.id}</code>\n\n{m.text}")
        except: pass
    bot.send_message(m.chat.id,"✅ Репорт отправлен модераторам")

@bot.message_handler(commands=["ответ"])
def answer(m):
    if not is_moder(m.from_user.id): return
    touch(m.from_user.id)
    try:
        _, rid, text = m.text.split(maxsplit=2)
        rid = int(rid)
        sql.execute("SELECT user_id FROM support_reports WHERE id=? AND answered=0",(rid,))
        row = sql.fetchone()
        if not row: bot.reply_to(m,"❌ Репорт не найден"); return
        bot.send_message(row[0],f"💬 <b>Ответ модератора</b>\n\n{text}")
        sql.execute("UPDATE support_reports SET answered=1 WHERE id=?",(rid,))
        db.commit()
        bot.reply_to(m,"✅ Ответ отправлен")
    except: bot.reply_to(m,"❌ /ответ ID текст")

# ================= MODERATORS =================
@bot.message_handler(func=lambda m: m.text.startswith("+модер"))
def add_mod(m):
    if not is_owner(m.from_user.id): return
    try:
        uid = int(m.text.split()[1])
        sql.execute("INSERT OR IGNORE INTO moderators VALUES (?)",(uid,))
        db.commit()
        bot.reply_to(m,"✅ Модератор добавлен")
    except: bot.reply_to(m,"❌ +модер user_id")

@bot.message_handler(func=lambda m: m.text.startswith("-модер"))
def del_mod(m):
    if not is_owner(m.from_user.id): return
    try:
        uid = int(m.text.split()[1])
        sql.execute("DELETE FROM moderators WHERE user_id=?",(uid,))
        db.commit()
        bot.reply_to(m,"✅ Модератор снят")
    except: bot.reply_to(m,"❌ -модер user_id")

@bot.message_handler(commands=["модеры"])
def list_mods(m):
    if not is_moder(m.from_user.id): return
    touch(m.from_user.id)
    text = "👮 <b>Модераторы:</b>\n\n"
    all_mods = set(OWNER_IDS)
    sql.execute("SELECT user_id FROM moderators")
    all_mods.update(x[0] for x in sql.fetchall())
    for uid in all_mods:
        text += f"{get_status(uid)} {uname(uid)}\n"
    bot.send_message(m.chat.id,text)

# ================= ACTIVITY TRACK =================
@bot.message_handler(func=lambda m: True)
def track_activity(m):
    touch(m.from_user.id)

# ================= RUN ====================
print("BOT STARTED")
bot.infinity_polling()
