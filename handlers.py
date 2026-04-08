"""
Модуль с обработчиками команд бота (только для студентов).
Файл: handlers.py
"""

import logging
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    get_or_create_student,
    get_student_by_telegram_id,
    get_student_courses_count,
    get_student_courses,
    get_lessons_for_student,
    get_homeworks_with_status,
    get_recent_grades
)

logger = logging.getLogger(__name__)
router = Router()

# ========== КЛАВИАТУРЫ ==========

def main_menu_keyboard():
    """Главное меню для студентов"""
    buttons = [
        [KeyboardButton(text="📅 Расписание")],
        [KeyboardButton(text="❗ ДЗ"), KeyboardButton(text="📊 Оценки")],
        [KeyboardButton(text="❓ FAQ"), KeyboardButton(text="ℹ️ Помощь")]
    ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

# ========== ОБРАБОТЧИКИ КОМАНД ==========

@router.message(Command("start"))
async def cmd_start(message: Message):
    """Обработчик команды /start"""
    telegram_id = message.from_user.id

    # Получаем или создаем студента
    from_user = message.from_user
    student, is_new = get_or_create_student(
        telegram_id,
        from_user.full_name,
        from_user.username
    )

    # Проверяем, есть ли у студента курсы
    courses_count = get_student_courses_count(student['id'])

    if courses_count == 0:
        welcome_text = (
            f"👋 Добро пожаловать, {student['full_name']}!\n\n"
            f"✅ Вы успешно зарегистрированы в системе.\n\n"
            f"📚 Вы пока не записаны ни на один курс.\n\n"
            f"🤖 Я ваш помощник в обучении. Вот что я умею:\n"
            f"📅 Расписание - просмотр занятий\n"
            f"❗ ДЗ - домашние задания\n"
            f"📊 Оценки - успеваемость\n"
            f"❓ FAQ - ответы на вопросы\n\n"
            f"📞 Для записи на курсы перейдите на наш сайт: @admin_username \nили свяжитесь с администратором: @admin_username"
        )
    else:
        courses = get_student_courses(student['id'])
        courses_list = "\n".join([f"• {c['course_name']}" for c in courses[:3]])
        if len(courses) > 3:
            courses_list += f"\n• и еще {len(courses) - 3} курс(ов)"

        welcome_text = (
            f"👋 С возвращением, {student['full_name']}!\n\n"
            f"📚 Ваши курсы:\n{courses_list}\n\n"
            f"🤖 Я ваш помощник в обучении. Используйте меню ниже:"
        )

    await message.answer(
        welcome_text,
        reply_markup=main_menu_keyboard()
    )

# ========== РАСПИСАНИЕ ==========

@router.message(Command("schedule"))
@router.message(F.text == "📅 Расписание")
async def cmd_schedule_menu(message: Message):
    """Меню выбора расписания"""
    telegram_id = message.from_user.id
    student = get_student_by_telegram_id(telegram_id)

    if not student:
        await message.answer("❌ Вы не зарегистрированы. Используйте /start")
        return

    courses_count = get_student_courses_count(student['id'])
    if courses_count == 0:
        await message.answer(
            "📚 У вас пока нет активных курсов\n\n"
            "Расписание появится после зачисления на обучение.\n"
            "Свяжитесь с администратором: @admin_username",
            reply_markup=main_menu_keyboard()
        )
        return

    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="📅 Сегодня", callback_data="schedule_today")
    keyboard.button(text="📅 Неделя", callback_data="schedule_week")
    keyboard.button(text="📅 Месяц", callback_data="schedule_month")
    keyboard.adjust(1, 2)

    await message.answer(
        "📅 Выберите период для расписания:",
        reply_markup=keyboard.as_markup()
    )

@router.callback_query(F.data.startswith("schedule_"))
async def callback_schedule(callback: CallbackQuery):
    """Обработка выбора расписания"""
    await callback.message.delete()

    telegram_id = callback.from_user.id
    student = get_student_by_telegram_id(telegram_id)

    if not student:
        await callback.message.answer("❌ Вы не зарегистрированы. Используйте /start")
        await callback.answer()
        return

    courses_count = get_student_courses_count(student['id'])
    if courses_count == 0:
        await callback.message.answer(
            "📚 У вас пока нет активных курсов",
            reply_markup=main_menu_keyboard()
        )
        await callback.answer()
        return

    period = callback.data.split("_")[1]
    today = datetime.now()

    if period == "today":
        start_date = today
        end_date = today
        title = "на сегодня"
    elif period == "week":
        start_date = today
        end_date = today + timedelta(days=7)
        title = "на неделю"
    elif period == "month":
        start_date = today
        end_date = today + timedelta(days=30)
        title = "на месяц"
    else:
        await callback.answer()
        return

    lessons = get_lessons_for_student(student['id'], start_date, end_date)

    # ВСЕГДА создаем кнопку "Назад к выбору"
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="◀️ Назад к выбору", callback_data="back_to_schedule_menu")

    if not lessons:
        await callback.message.answer(
            f"📅 На {title} занятий по вашим курсам нет.\n\n"
            f"Выберите другой период для просмотра расписания.",
            reply_markup=keyboard.as_markup()  # ← Кнопка "Назад" есть!
        )
        await callback.answer()
        return

    text = f"📅 Расписание {title}:\n\n"

    # Группируем по дням
    current_date = None
    for lesson in lessons:
        lesson_date = datetime.strptime(lesson['lesson_date'], "%Y-%m-%d %H:%M:%S")
        date_str = lesson_date.strftime("%d.%m.%Y")
        time_str = lesson_date.strftime("%H:%M")

        if current_date != date_str:
            current_date = date_str
            text += f"\n📆 {date_str}\n"

        text += f"   ⏰ {time_str} — {lesson['course_name']}\n"
        text += f"      {lesson['lesson_title']}\n"
        if lesson.get('meeting_link'):
            text += f"      🔗 {lesson['meeting_link']}\n"

    await callback.message.answer(
        text,
        reply_markup=keyboard.as_markup()  # ← Кнопка "Назад" есть и здесь!
    )
    await callback.answer()

@router.callback_query(F.data == "back_to_schedule_menu")
async def callback_back_to_schedule_menu(callback: CallbackQuery):
    """Возврат к меню выбора расписания"""
    await callback.message.delete()

    telegram_id = callback.from_user.id
    student = get_student_by_telegram_id(telegram_id)

    if not student:
        await callback.message.answer("❌ Вы не зарегистрированы. Используйте /start")
        await callback.answer()
        return

    # Проверяем, есть ли курсы у студента
    courses_count = get_student_courses_count(student['id'])
    if courses_count == 0:
        await callback.message.answer(
            "📚 У вас пока нет активных курсов",
            reply_markup=main_menu_keyboard()
        )
        await callback.answer()
        return

    # Показываем меню выбора расписания
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="📅 Сегодня", callback_data="schedule_today")
    keyboard.button(text="📅 Неделя", callback_data="schedule_week")
    keyboard.button(text="📅 Месяц", callback_data="schedule_month")
    keyboard.adjust(1, 2)

    await callback.message.answer(
        "📅 Выберите период для расписания:",
        reply_markup=keyboard.as_markup()
    )
    await callback.answer()

# ========== ДОМАШНИЕ ЗАДАНИЯ (ДЗ) ==========

@router.message(Command("hw"))
@router.message(F.text == "❗ ДЗ")
async def cmd_homeworks(message: Message):
    """Просмотр домашних заданий"""
    telegram_id = message.from_user.id
    student = get_student_by_telegram_id(telegram_id)

    if not student:
        await message.answer("❌ Вы не зарегистрированы. Используйте /start")
        return

    courses_count = get_student_courses_count(student['id'])
    if courses_count == 0:
        await message.answer(
            "📚 У вас пока нет активных курсов\n\n"
            "Домашние задания появятся после зачисления на обучение.\n"
            "Свяжитесь с администратором: @admin_username",
            reply_markup=main_menu_keyboard()
        )
        return

    homeworks = get_homeworks_with_status(student['id'])

    if not any(homeworks.values()):
        await message.answer(
            "❗ У вас нет активных заданий. Отдыхайте! 🎉",
            reply_markup=main_menu_keyboard()
        )
        return

    text = "❗ Мои домашние задания:\n\n"

    # ⏳ ОЖИДАЮТ ПРОВЕРКИ
    if homeworks['waiting_check']:
        text += "⏳ Ожидают проверки:\n"
        for hw in homeworks['waiting_check']:
            text += f"❗ {hw['lesson_title']}\n"
            if hw.get('submission_date'):
                date = hw['submission_date'].split()[0] if ' ' in hw['submission_date'] else hw['submission_date']
                text += f"   Сдано: {date}\n"
        text += "\n"

    # 📝 ОЖИДАЮТ СДАЧИ
    if homeworks['pending']:
        text += "📝 Ожидают сдачи:\n"
        for hw in homeworks['pending']:
            deadline = hw['deadline'].split()[0] if ' ' in hw['deadline'] else hw['deadline']
            text += f"❗ {hw['lesson_title']}\n"
            text += f"   Дедлайн: {deadline}\n"
            if hw.get('task_description'):
                desc = hw['task_description'][:70] + "..." if len(hw['task_description']) > 70 else hw['task_description']
                text += f"   Задание: {desc}\n"
        text += "\n"

    # ⚠️ ПРОСРОЧЕННЫЕ
    if homeworks['overdue']:
        text += "⚠️ Просрочено:\n"
        for hw in homeworks['overdue']:
            deadline = hw['deadline'].split()[0] if ' ' in hw['deadline'] else hw['deadline']
            text += f"❗ {hw['lesson_title']}\n"
            text += f"   Дедлайн был: {deadline}\n"
            if hw.get('task_description'):
                desc = hw['task_description'][:70] + "..." if len(hw['task_description']) > 70 else hw['task_description']
                text += f"   Задание: {desc}\n"
            text += f"   Сдайте как можно скорее!\n"
        text += "\n"

    await message.answer(
        text,
        reply_markup=main_menu_keyboard()
    )

# ========== ОЦЕНКИ ==========

@router.message(Command("grades"))
@router.message(F.text == "📊 Оценки")
async def cmd_grades(message: Message):
    """Просмотр оценок студента"""
    telegram_id = message.from_user.id
    student = get_student_by_telegram_id(telegram_id)

    if not student:
        await message.answer("❌ Вы не зарегистрированы. Используйте /start")
        return

    courses_count = get_student_courses_count(student['id'])
    if courses_count == 0:
        await message.answer(
            "📚 У вас пока нет активных курсов\n\n"
            "Оценки появятся после зачисления на обучение.\n"
            "Свяжитесь с администратором: @admin_username",
            reply_markup=main_menu_keyboard()
        )
        return

    grades = get_recent_grades(student['id'])

    if not grades:
        await message.answer(
            "📊 У вас пока нет проверенных работ.\n"
            "Как только преподаватель проверит задание, я сразу сообщу вам!",
            reply_markup=main_menu_keyboard()
        )
        return

    text = "📊 Мои оценки:\n\n"
    for g in grades:
        text += f"✅ {g['lesson_title']} — {g['grade']}\n"
        if g['comment']:
            text += f"   💬 {g['comment']}\n"
        if g['review_date']:
            date = g['review_date'].split()[0] if ' ' in g['review_date'] else g['review_date']
            text += f"   📅 {date}\n"
        text += "\n"

    await message.answer(
        text,
        reply_markup=main_menu_keyboard()
    )

# ========== FAQ ==========

@router.message(Command("faq"))
@router.message(F.text == "❓ FAQ")
async def cmd_faq(message: Message):
    """Часто задаваемые вопросы"""
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="📚 Как сдать ДЗ?", callback_data="faq_homework")
    keyboard.button(text="💳 Как оплатить?", callback_data="faq_payment")
    keyboard.button(text="🔗 Где найти запись?", callback_data="faq_recordings")
    keyboard.button(text="👨‍🏫 Связаться с преподавателем", callback_data="faq_contact")
    keyboard.adjust(2, 2)

    await message.answer(
        "❓ Часто задаваемые вопросы:\n\n"
        "Выберите интересующую тему:",
        reply_markup=keyboard.as_markup()
    )

@router.callback_query(F.data == "faq_back")
async def callback_faq_back(callback: CallbackQuery):
    """Возврат к списку FAQ"""
    await callback.message.delete()
    await cmd_faq(callback.message)
    await callback.answer()

@router.callback_query(F.data.startswith("faq_"))
async def callback_faq(callback: CallbackQuery):
    """Обработка конкретных вопросов FAQ"""
    if callback.data == "faq_back":
        return

    question = callback.data.split("_")[1]

    answers = {
        "homework": "📚 Как сдать домашнее задание?\n\n"
                   "Домашние задания сдаются через LMS по ссылке:\n"
                   "https://lms.onlineschool.ru\n\n"
                   "Инструкция: https://lms.onlineschool.ru/help",

        "payment": "💳 Как оплатить обучение?\n\n"
                  "Оплатить можно на странице:\n"
                  "https://onlineschool.ru/payment\n\n"
                  "Доступные способы: карты РФ, SBP, PayPal",

        "recordings": "🔗 Где найти запись вебинара?\n\n"
                     "Записи всех вебинаров доступны в разделе "
                     "'Материалы' вашего курса в LMS.\n\n"
                     "Ссылка: https://lms.onlineschool.ru/materials",

        "contact": "👨‍🏫 Как связаться с преподавателем?\n\n"
                  "Написать преподавателю можно:\n"
                  "• В личные сообщения Telegram: @teacher\n"
                  "• Через форму в LMS: https://lms.onlineschool.ru/contact\n"
                  "• По email: teacher@onlineschool.ru"
    }

    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="◀️ Назад к FAQ", callback_data="faq_back")

    await callback.message.edit_text(
        answers.get(question, "Ответ не найден"),
        reply_markup=keyboard.as_markup()
    )
    await callback.answer()

# ========== ПОМОЩЬ ==========

@router.message(Command("help"))
@router.message(F.text == "ℹ️ Помощь")
async def cmd_help(message: Message):
    """Справка по командам"""
    await message.answer(
        "ℹ️ Справка по командам:\n\n"
        "/schedule - расписание занятий\n"
        "/hw - домашние задания\n"
        "/grades - мои оценки\n"
        "/faq - часто задаваемые вопросы\n\n"
        "📞 Контакты администратора: @admin_username",
        reply_markup=main_menu_keyboard()
    )

# ========== ГЛАВНОЕ МЕНЮ ==========

@router.message(F.text == "🏠 Главное меню")
async def handle_main_menu_button(message: Message, state: FSMContext):
    """Возврат в главное меню"""
    await state.clear()
    await cmd_start(message, state)