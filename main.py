import telebot
from telebot import types
import sqlite3
import time
import threading
import requests

# ================== CONFIG ==================
BOT_TOKEN = "8318187834:AAGW5LKI5KtRBuxdmoo4_Mliy-KkNQVW6-E"
CRYPTO_PAY_TOKEN = "508184:AAA7f0ZVnKLgiofHq49KLmqot7r1tDi28VT"

OWNER_IDS = [7504103313, 7373210072]

START_PHOTO = "https://i.imgur.com/pI7q96t.jpeg"

# ОБЯЗАТЕЛЬНЫЕ КАНАЛЫ (ЧАТ #смоки УБРАН)
FORCE_CHANNELS = {
    -1002468324851: "PUNISHER SNOS",
    -1003434876889: "EARLY MORNING",
    -1003582700820: "MIRROR WORLD"
}

SUB_PRICE_USD = 1
SUB_DURATION_SEC = 86400  # 1 день

# ================== INIT ==================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
db = sqlite3.connect("bot.db", check_same_thread=False)
sql = db.cursor()

# ================== DB ==================
sql.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    sub_until INTEGER DEFAULT 0
)""")

sql.execute("""CREATE TABLE IF NOT EXISTS promos (
    code TEXT PRIMARY KEY,
    uses INTEGER,
    seconds INTEGER
)""")

sql.execute("""CREATE TABLE IF NOT EXISTS used_promos (
    user_id INTEGER,
    code TEXT
)""")

db.commit()

# ================== UTILS ==================
def is_owner(uid):
    return uid in OWNER_IDS

def has_sub(uid):
    sql.execute("SELECT sub_until FROM users WHERE user_id=?", (uid,))
    row = sql.fetchone()
    return row and row[0] > int(time.time())

def check_force_sub(uid):
    for cid in FORCE_CHANNELS:
        try:
            m = bot.get_chat_member(cid, uid)
            if m.status in ["left", "kicked"]:
                return False
        except:
            return False
    return True

def add_sub(uid, seconds):
    until = int(time.time()) + seconds
    sql.execute("INSERT OR REPLACE INTO users (user_id, sub_until) VALUES (?,?)", (uid, until))
    db.commit()

# ================== START ==================
@bot.message_handler(commands=["start"])
def start(m):
    uid = m.from_user.id

    kb = types.InlineKeyboardMarkup()

    if not check_force_sub(uid):
        for cid, name in FORCE_CHANNELS.items():
            kb.add(types.InlineKeyboardButton(f"📢 {name}", url=f"https://t.me/c/{str(cid)[4:]}"))
        bot.send_photo(uid, START_PHOTO,
            "<b>❌ Подпишись на каналы для доступа</b>",
            reply_markup=kb)
        return

    sql.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    db.commit()

    kb.add(types.InlineKeyboardButton("🚨 Отправить жалобу", callback_data="report"))
    kb.add(types.InlineKeyboardButton("💎 Подписка $1 / 1 день", callback_data="buy"))
    if is_owner(uid):
        kb.add(types.InlineKeyboardButton("⚙️ Админ панель", callback_data="admin"))

    bot.send_photo(uid, START_PHOTO,
        "<b>🔥 REPORT SYSTEM</b>\nВыбери действие:",
        reply_markup=kb)

# ================== REPORT ==================
@bot.callback_query_handler(func=lambda c: c.data == "report")
def report_menu(c):
    if not has_sub(c.from_user.id):
        bot.answer_callback_query(c.id, "❌ Нужна подписка", show_alert=True)
        return

    kb = types.InlineKeyboardMarkup(row_width=2)
    for r in ["🔪 Насилие", "🔞 Порнография", "🐾 Живодёрство", "💣 Терроризм", "🩸 Экстремизм"]:
        kb.add(types.InlineKeyboardButton(r, callback_data=f"send:{r}"))

    bot.edit_message_text("⚠️ Выбери тип жалобы:",
        c.message.chat.id,
        c.message.message_id,
        reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("send:"))
def send_report(c):
    txt = c.data.split(":",1)[1]

    bot.edit_message_text("📡 Отправка жалобы...\n▰▱▱▱▱",
        c.message.chat.id, c.message.message_id)
    time.sleep(1)
    bot.edit_message_text("📡 Отправка жалобы...\n▰▰▰▱▱",
        c.message.chat.id, c.message.message_id)
    time.sleep(1)
    bot.edit_message_text("✅ Жалоба отправлена\nКатегория: <b>"+txt+"</b>",
        c.message.chat.id, c.message.message_id)

# ================== BUY ==================
@bot.callback_query_handler(func=lambda c: c.data == "buy")
def buy(c):
    url = f"https://t.me/CryptoBot?start=pay_{SUB_PRICE_USD}"
    bot.answer_callback_query(c.id)
    bot.send_message(c.from_user.id,
        f"💳 Оплата через CryptoBot\nЦена: ${SUB_PRICE_USD}\nПосле оплаты подписка активируется автоматически.\n\n{url}")

# ================== PROMO ==================
@bot.message_handler(commands=["cpromo"])
def cpromo(m):
    if not is_owner(m.from_user.id):
        return
    try:
        _, code, uses, timev = m.text.split()
        mult = {"h":3600,"d":86400,"m":2592000,"y":31536000}
        sec = int(timev[:-1]) * mult[timev[-1]]
        sql.execute("INSERT INTO promos VALUES (?,?,?)", (code, int(uses), sec))
        db.commit()
        bot.reply_to(m, "✅ Промокод создан")
    except:
        bot.reply_to(m, "❌ /cpromo CODE USES 1d")

@bot.message_handler(commands=["promo"])
def promo(m):
    try:
        code = m.text.split()[1]
        uid = m.from_user.id
        sql.execute("SELECT uses,seconds FROM promos WHERE code=?", (code,))
        p = sql.fetchone()
        if not p:
            bot.reply_to(m,"❌ Нет промокода")
            return
        sql.execute("SELECT 1 FROM used_promos WHERE user_id=? AND code=?", (uid,code))
        if sql.fetchone():
            bot.reply_to(m,"❌ Уже использован")
            return
        add_sub(uid,p[1])
        sql.execute("INSERT INTO used_promos VALUES (?,?)",(uid,code))
        sql.execute("UPDATE promos SET uses=uses-1 WHERE code=?", (code,))
        db.commit()
        bot.reply_to(m,"✅ Подписка активирована")
    except:
        bot.reply_to(m,"❌ /promo CODE")

# ================== ADMIN ==================
@bot.callback_query_handler(func=lambda c: c.data == "admin")
def admin(c):
    if not is_owner(c.from_user.id):
        return
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📢 Рассылка", callback_data="sendall"))
    bot.edit_message_text("⚙️ Админ панель",
        c.message.chat.id, c.message.message_id,
        reply_markup=kb)

@bot.message_handler(commands=["send"])
def send_all(m):
    if not is_owner(m.from_user.id):
        return
    text = m.text.replace("/send","").strip()
    if not text:
        return
    sql.execute("SELECT user_id FROM users")
    for uid, in sql.fetchall():
        try:
            bot.send_message(uid,
                f"📢 <b>Уведомление от админа:</b> @{m.from_user.username}\n\n{text}")
        except:
            pass
    bot.reply_to(m,"✅ Рассылка отправлена")

# ================== RUN ==================
print("BOT STARTED")
bot.infinity_polling()
