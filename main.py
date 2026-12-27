import asyncio
import logging
import os
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from bot.handlers import router
from bot.storage import init_db

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN or TOKEN.startswith("PASTE_"):
    raise RuntimeError("Set BOT_TOKEN in your .env file.")

async def main():
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
