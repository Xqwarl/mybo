import os
import json
import time
import asyncio
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, FSInputFile
from yt_dlp import YoutubeDL
import sys

# ------------------- АВТООТКЛЮЧЕНИЕ -------------------
now_utc = datetime.utcnow()
now_msk = now_utc + timedelta(hours=3)
if 1 <= now_msk.hour < 6:
    print("🤖 Бот временно выключен с 01:00 до 06:00 МСК.")
    sys.exit()
# ------------------------------------------------------

TOKEN = "7772820876:AAEGz0yX4iPzL4fxkBBeOmwtk0KmRe966e0"
ADMIN_IDS = [8099763592, 5764884543, 5056559064]
CHANNEL_USERNAME = "@TokDropX"

bot = Bot(token=TOKEN)
dp = Dispatcher()

USERS_FILE = "users.json"
STATS_FILE = "stats.json"
REF_FILE = "referrals.json"
ERROR_LOG = "errors.log"
user_states = {}
pending_sub_messages = {}

for file, default in [(USERS_FILE, {}), (STATS_FILE, {"downloads": 0}), (REF_FILE, {})]:
    if not os.path.exists(file):
        with open(file, "w") as f:
            json.dump(default, f)

def log_error(e):
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {str(e)}\n")

def update_user(user_id):
    try:
        with open(USERS_FILE, "r") as f:
            users = json.load(f)
        users[str(user_id)] = int(time.time())
        with open(USERS_FILE, "w") as f:
            json.dump(users, f)
    except Exception as e:
        log_error(e)

def increment_downloads():
    try:
        with open(STATS_FILE, "r") as f:
            stats = json.load(f)
        stats["downloads"] += 1
        with open(STATS_FILE, "w") as f:
            json.dump(stats, f)
    except Exception as e:
        log_error(e)

async def is_subscribed(user_id):
    try:
        member = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status not in ["left", "kicked"]
    except:
        return False

@dp.message(CommandStart())
async def start(message: Message):
    update_user(message.from_user.id)
    kb = None
    if message.from_user.id in ADMIN_IDS:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Получить статистику", callback_data="stats"),
                InlineKeyboardButton(text="📢 Рассылка", callback_data="broadcast")
            ]
        ])
    await message.answer(
        "👋 Добро пожаловать!\n\n"
        "Скинь ссылку на TikTok — и получи видео без водяного знака.\n\n"
        "⚠️ Бот находится в бета-тестировании и пока поддерживает только TikTok.\n"
        "📢 Новости и обновления: @TokDropX",
        reply_markup=kb
    )

@dp.callback_query()
async def handle_callback(callback: CallbackQuery):
    uid = callback.from_user.id
    if callback.data == "stats" and uid in ADMIN_IDS:
        try:
            with open(USERS_FILE, "r") as f:
                users = json.load(f)
            with open(STATS_FILE, "r") as f:
                stats = json.load(f)
            with open(REF_FILE, "r") as f:
                refs = json.load(f)
            now = int(time.time())
            active = sum(1 for t in users.values() if now - t < 7 * 86400)
            ref_summary = "\n".join([f"🔗 {k}: {len(v)} чел." for k, v in refs.items()])
            await callback.message.answer(
                f"📊 Статистика:\n"
                f"👥 Всего пользователей: {len(users)}\n"
                f"✅ Активных за 7 дней: {active}\n"
                f"📥 Всего скачиваний: {stats['downloads']}\n\n"
                f"📈 Рефералы:\n{ref_summary or 'Нет данных'}"
            )
        except Exception as e:
            log_error(e)
            await callback.message.answer("⚠️ Ошибка при получении статистики.")
    elif callback.data == "broadcast" and uid in ADMIN_IDS:
        user_states[uid] = {"step": "text"}
        await callback.message.answer("✏️ Введите текст рассылки:")
    elif callback.data.startswith("checksub_"):
        user_id = int(callback.data.split("_")[1])
        subscribed = await is_subscribed(user_id)
        if subscribed:
            msg = pending_sub_messages.pop(user_id, None)
            if msg:
                await msg.delete()
            await callback.message.answer("✅ Проверка подписки успешна! Теперь отправьте ссылку снова.")
        else:
            await callback.message.answer("❌ Вы не подписаны на канал. Подпишитесь и нажмите кнопку снова.")

@dp.message()
async def handle_message(message: Message):
    uid = message.from_user.id
    text = message.text.strip()
    update_user(uid)

    # Работа с админскими рассылками
    if uid in ADMIN_IDS and uid in user_states:
        state = user_states[uid]
        if state["step"] == "text":
            state["text"] = text
            state["step"] = "time"
            await message.answer("🕒 Введите время рассылки (ДД.ММ.ГГГГ чч:мм) или 'Пропустить':")
            return
        elif state["step"] == "time":
            if text.lower() == "пропустить":
                state["send_time"] = time.time()
            else:
                try:
                    dt = datetime.strptime(text, "%d.%m.%Y %H:%M")
                    state["send_time"] = dt.timestamp()
                except:
                    return await message.answer("❌ Неверный формат. Попробуй ещё раз.")
            state["step"] = "buttons"
            await message.answer("🔘 Введите кнопки и ссылки (по одной в строке: 'Текст | https://...') или 'Пропустить':")
            return
        elif state["step"] == "buttons":
            buttons = []
            if text.lower() != "пропустить":
                for line in text.split("\n"):
                    if "|" in line:
                        btn_text, btn_url = line.split("|", 1)
                        buttons.append(InlineKeyboardButton(text=btn_text.strip(), url=btn_url.strip()))
            markup = InlineKeyboardMarkup(inline_keyboard=[[btn] for btn in buttons]) if buttons else None
            delay = max(0, int(state["send_time"] - time.time()))
            await message.answer(f"✅ Рассылка запланирована через {delay} сек.")
            await asyncio.sleep(delay)
            with open(USERS_FILE, "r") as f:
                users = json.load(f)
            sent = 0
            start_time = time.time()
            for uid2 in users.keys():
                try:
                    await bot.send_message(chat_id=int(uid2), text=state["text"], reply_markup=markup)
                    sent += 1
                    await asyncio.sleep(0.1)
                except Exception as e:
                    log_error(e)
            duration = int(time.time() - start_time)
            h, m, s = duration//3600, (duration%3600)//60, duration%60
            await bot.send_message(
                chat_id=ADMIN_IDS[0],
                text=(f"📤 Рассылка завершена\n"
                      f"✅ Отправлено: {sent} из {len(users)}\n"
                      f"⏱️ Длилась: {h}ч {m}м {s}с")
            )
            user_states.pop(uid)
            return

    # Работа с TikTok
    if "tiktok.com" in text or "vm.tiktok.com" in text:
        subscribed = await is_subscribed(uid)
        if not subscribed:
            msg = await message.answer(
                "⚠️ Чтобы скачать видео, подпишитесь на канал @TokDropX",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="✅ Проверить подписку", callback_data=f"checksub_{uid}")]]
                )
            )
            pending_sub_messages[uid] = msg
            return

        loading_msg = await message.answer("⏳ Загружаю видео...")
        try:
            ydl_opts = {'quiet': True, 'noplaylist': True, 'format': 'mp4[filesize<50M]', 'outtmpl': 'video.mp4'}
            with YoutubeDL(ydl_opts) as ydl:
                ydl.download([text])

            if os.path.exists("video.mp4") and os.path.getsize("video.mp4") > 10000:
                increment_downloads()
                await bot.send_video(chat_id=uid, video=FSInputFile("video.mp4"),
                                     caption="Вот ваше видео 🎬\nСпасибо, что пользуетесь нашим ботом — @TokDropXBot")
                await loading_msg.delete()
                os.remove("video.mp4")
            else:
                await loading_msg.edit_text("❌ Ошибка при скачивании видео. Попробуйте позже.")
        except Exception as e:
            log_error(e)
            await loading_msg.edit_text("❌ Ошибка при скачивании видео. Попробуйте позже.")

if __name__ == "__main__":
    asyncio.run(dp.start_polling(bot))
