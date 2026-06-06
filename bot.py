import os
import logging
import asyncio
import sqlite3
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
import yt_dlp

# Logging sozlamalari
logging.basicConfig(level=logging.INFO)

# Telegram Bot Tokeningizni shu yerga yozing
TOKEN = "7290635384:AAHwG6YVjV8BWhuUuD6F4zV6GgXN5M6D789"  # O'zingizning haqiqiy tokenigizni qo'ying
ADMIN_ID = 5123456789  # O'zingizning Telegram ID'ingizni yozing

# Majburiy kanal username'i
REQUIRED_CHANNEL = "@dls26akks"

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Ma'lumotlar bazasini sozlash
conn = sqlite3.connect("bot_users.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT
)
""")
conn.commit()

# Majburiy obunani tekshirish funksiyasi
async def check_subscription(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=REQUIRED_CHANNEL, user_id=user_id)
        if member.status in ["member", "administrator", "creator"]:
            return True
        return False
    except Exception as e:
        logging.error(f"Obunani tekshirishda xatolik: {e}")
        return False

# Obuna bo'lish klaviaturasi
def get_sub_keyboard():
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Kanalga obuna bo'lish", url=f"https://t.me/{REQUIRED_CHANNEL.lstrip('@')}"))
    builder.row(InlineKeyboardButton(text="Obunani tekshirish", callback_data="check_sub"))
    return builder.as_markup()

# Foydalanuvchini bazaga qo'shish
def add_user(user_id: int, username: str):
    try:
        cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
        conn.commit()
    except Exception as e:
        logging.error(f"Bazaga qo'shishda xatolik: {e}")

# /start komandasi
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    add_user(message.from_user.id, message.from_user.username)
    
    if not await check_subscription(message.from_user.id):
        await message.answer(
            f"Botdan foydalanish uchun homiy kanalimizga obuna bo'ling:\n{REQUIRED_CHANNEL}",
            reply_markup=get_sub_keyboard()
        )
        return

    await message.answer(
        "Xush kelibsiz!\n\n"
        "1. Menga YouTube yoki Instagram havolasini yuboring (Video yoki Audio yuklab beraman).\n"
        "2. Yoki shunchaki qo'shiqchi va qo'shiq nomini yozib yuboring (Men uni qidirib topib beraman)."
    )

# Obunani tekshirish tugmasi bosilganda
@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(callback: types.CallbackQuery):
    if await check_subscription(callback.from_user.id):
        await callback.message.answer("Rahmat! Obuna tasdiqlandi. Endi botdan to'liq foydalanishingiz mumkin.")
        await callback.answer()
    else:
        await callback.answer("Siz hali kanalga obuna bo'lmadingiz!", show_alert=True)

# Admin uchun /stat komandasi
@dp.message(Command("stat"))
async def stat_cmd(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    await message.answer(f"Botdagi umumiy foydalanuvchilar soni: {count} ta")

# Havola yoki Qidiruv matni kelganda ishlovchi asosiy funksiya
@dp.message()
async def handle_message(message: types.Message):
    if not await check_subscription(message.from_user.id):
        await message.answer(
            f"Botdan foydalanish uchun homiy kanalimizga obuna bo'ling:\n{REQUIRED_CHANNEL}",
            reply_markup=get_sub_keyboard()
        )
        return

    text = message.text.strip()
    status_msg = await message.answer("So'rovingiz qayta ishlanmoqda, iltimos kuting...")

    # yt-dlp uchun umumiy xavfsiz sozlamalar (cookies.txt faylini ulash bilan)
    ydl_opts = {
        'outtmpl': 'downloads/%(title)s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
    }
    
    # Agar cookies.txt fayli mavjud bo'lsa, uni ishlatish
    if os.path.exists("cookies.txt"):
        ydl_opts['cookiefile'] = 'cookies.txt'

    # Matn havola (link) ekanligini tekshirish
    is_url = text.startswith("http://") or text.startswith("https://")

    try:
        if is_url:
            # HAVOLA ORQALI YUKLASH (Video va Audio tanlash imkoniyati)
            await status_msg.edit_text("Havola aniqlandi. Turini tanlang:", reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(text="🎬 Video yuklash", callback_data=f"dl_video:{text}"),
                        InlineKeyboardButton(text="🎵 MP3 (Audio) yuklash", callback_data=f"dl_audio:{text}")
                    ]
                ]
            ))
        else:
            # QIDIRUV (Qo'shiqchi va qo'shiq nomi bo'iycha YouTube'dan qidirish)
            await status_msg.edit_text(f"🔍 YouTube'dan qidirilmoqda: '{text}'...")
            
            ydl_opts['format'] = 'bestaudio/best'
            ydl_opts['default_search'] = 'ytsearch'
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"ytsearch1:{text}", download=True)
                if not info or 'entries' not in info or not info['entries']:
                    await status_msg.edit_text("Afsuski, hech narsa topilmadi.")
                    return
                
                video_data = info['entries'][0]
                file_path = ydl.prepare_filename(video_data)
                
                # Fayl formatini mp3 ga yaqinlashtirish yoki o'z holatida yuborish
                await status_msg.edit_text("Audio tayyorlanmoqda, hozir yuboraman...")
                audio_file = types.FSInputFile(file_path)
                await message.answer_audio(audio=audio_file, title=video_data.get('title'))
                
                # Yuklangan faylni o'chirish (serverda joy to'lmasligi uchun)
                if os.path.exists(file_path):
                    os.remove(file_path)
                    
            await status_msg.delete()

    except Exception as e:
        logging.error(f"Xatolik yuz berdi: {e}")
        await status_msg.edit_text("Yuklashda yoki qidirishda xatolik yuz berdi. Havolani yoki nomni qayta tekshirib ko'ring.")

# Havoladan Video yoki Audio yuklash callback qayta ishlovchisi
@dp.callback_query(F.data.startswith("dl_"))
async def process_download_callback(callback: types.CallbackQuery):
    action, url = callback.data.split(":", 1)
    await callback.message.edit_text("Fayl yuklab olinmoqda, iltimos kuting...")
    
    ydl_opts = {
        'outtmpl': 'downloads/%(title)s.%(ext)s',
        'quiet': True,
    }
    if os.path.exists("cookies.txt"):
        ydl_opts['cookiefile'] = 'cookies.txt'

    try:
        if action == "dl_video":
            ydl_opts['format'] = 'best[ext=mp4]/best'
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                file_path = ydl.prepare_filename(info)
                
                await callback.message.edit_text("Video telegramga yuklanmoqda...")
                video_file = types.FSInputFile(file_path)
                await callback.message.answer_video(video=video_file, caption=info.get('title'))
                
        elif action == "dl_audio":
            ydl_opts['format'] = 'bestaudio/best'
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                file_path = ydl.prepare_filename(info)
                
                await callback.message.edit_text("Audio telegramga yuklanmoqda...")
                audio_file = types.FSInputFile(file_path)
                await callback.message.answer_audio(audio=audio_file, title=info.get('title'))

        # Server xotirasini tozalash
        if os.path.exists(file_path):
            os.remove(file_path)
            
        await callback.message.delete()

    except Exception as e:
        logging.error(f"Callback yuklashda xatolik: {e}")
        await callback.message.edit_text("Ushbu havoladan yuklab olishning imkoni bo'lmadi.")
    
    await callback.answer()

# Botni ishga tushirish
async def main():
    if not os.path.exists("downloads"):
        os.makedirs("downloads")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
