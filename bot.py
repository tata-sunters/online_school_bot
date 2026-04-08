"""
Главный файл запуска Telegram-бота.
Файл: bot.py
"""

import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from database import init_database
from handlers import router
from scheduler import setup_scheduler

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Токен бота (получите у @BotFather)
BOT_TOKEN = "8534244823:AAE6LxNkXr00j9FoD-oFQ24uc-96kcdMAAo"


async def main():
    """Главная функция запуска бота"""
    # Инициализация базы данных
    logger.info("Инициализация базы данных...")
    init_database()
    logger.info("База данных готова")

    # Создание бота и диспетчера
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Подключение обработчиков
    dp.include_router(router)

    # Запуск планировщика
    setup_scheduler(bot)

    # Запуск бота
    logger.info("Бот запущен и готов к работе")
    await dp.start_polling(bot)


if __name__ == '__main__':
    asyncio.run(main())