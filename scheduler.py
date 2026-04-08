import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from database import get_upcoming_lessons, get_deadline_reminders
from aiogram import Bot

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()


async def check_upcoming_lessons(bot: Bot):
    """Проверка уроков каждую минуту"""
    try:
        now = datetime.now()
        # Ищем уроки, которые начнутся через час (с учетом возможных секунд)
        target_time = now + timedelta(hours=1)

        # Округляем до минут (отбрасываем секунды для поиска)
        target_minute = target_time.replace(second=0, microsecond=0)

        logger.info(f"Проверка уроков на {target_minute.strftime('%H:%M')}")

        lessons = get_upcoming_lessons(target_minute)

        if not lessons:
            logger.info("Уроков не найдено")
            return

        for lesson in lessons:
            logger.info(f"Найден урок: {lesson['title']} в {lesson['time']}, студентов: {len(lesson['students'])}")

            for student in lesson['students']:
                text = (
                    f"🔔 Напоминание о занятии!\n\n"
                    f"Через 1 час ({lesson['time']}) начнется урок:\n"
                    f"📚 {lesson['title']}\n\n"
                    f"🔗 {lesson['link']}"
                )
                try:
                    await bot.send_message(student['telegram_id'], text)
                    logger.info(f"✅ Напоминание отправлено {student['telegram_id']}")
                except Exception as e:
                    logger.error(f"❌ Ошибка отправки студенту {student['telegram_id']}: {e}")

    except Exception as e:
        logger.error(f"Ошибка в check_upcoming_lessons: {e}")


async def check_deadlines(bot: Bot):
    """Проверка дедлайнов каждый день в 20:00"""
    try:
        logger.info("Проверка дедлайнов...")
        students = get_deadline_reminders()

        if not students:
            logger.info("Дедлайнов на завтра нет")
            return

        for student in students:
            text = (
                f"⏰ Напоминание о дедлайне!\n\n"
                f"Завтра ({student['deadline_date']}) истекает срок сдачи:\n"
                f"📚 {student['lesson_title']}\n\n"
                f"Успейте сдать задание!"
            )
            try:
                await bot.send_message(student['telegram_id'], text)
                logger.info(f"✅ Напоминание о дедлайне отправлено {student['telegram_id']}")
            except Exception as e:
                logger.error(f"❌ Ошибка отправки дедлайна {student['telegram_id']}: {e}")

    except Exception as e:
        logger.error(f"Ошибка в check_deadlines: {e}")


def setup_scheduler(bot: Bot):
    """Настройка планировщика"""
    try:
        # Проверка уроков каждую минуту
        scheduler.add_job(
            check_upcoming_lessons,
            IntervalTrigger(minutes=1),
            args=[bot],
            id="lesson_reminders"
        )
        logger.info("✅ Задача проверки уроков добавлена (каждую минуту)")

        # Проверка дедлайнов каждый день в 20:00
        scheduler.add_job(
            check_deadlines,
            CronTrigger(hour=20, minute=0),
            args=[bot],
            id="deadline_reminders"
        )
        logger.info("✅ Задача проверки дедлайнов добавлена (ежедневно в 20:00)")

        scheduler.start()
        logger.info("🚀 Планировщик запущен")

    except Exception as e:
        logger.error(f"❌ Ошибка настройки планировщика: {e}")