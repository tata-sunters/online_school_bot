"""
Модуль для работы с базой данных.
Файл: database.py
"""

import sqlite3
from datetime import datetime, timedelta

DB_PATH = "school.db"

def init_database():
    """
    Создает базу данных и таблицы при первом запуске.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Включаем поддержку внешних ключей
    cursor.execute("PRAGMA foreign_keys = ON")

    # Создание таблицы студентов
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            username TEXT,
            phone TEXT,
            email TEXT,
            registration_date TEXT DEFAULT CURRENT_DATE,
            status TEXT DEFAULT 'active'
        )
    """)

    # Создание таблицы курсов
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_name TEXT NOT NULL,
            description TEXT
        )
    """)

    # Создание таблицы уроков
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            lesson_title TEXT NOT NULL,
            lesson_date TEXT NOT NULL,
            meeting_link TEXT,
            FOREIGN KEY (course_id) REFERENCES courses (id)
        )
    """)

    # Создание таблицы домашних заданий
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS homeworks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lesson_id INTEGER NOT NULL UNIQUE,
            task_description TEXT NOT NULL,
            deadline TEXT NOT NULL,
            FOREIGN KEY (lesson_id) REFERENCES lessons (id)
        )
    """)

    # Создание таблицы сданных работ
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            homework_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            submission_date TEXT DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (homework_id) REFERENCES homeworks (id),
            FOREIGN KEY (student_id) REFERENCES students (id),
            UNIQUE(homework_id, student_id)
        )
    """)

    # Создание таблицы оценок
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER NOT NULL UNIQUE,
            grade INTEGER NOT NULL,
            comment TEXT,
            review_date TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (submission_id) REFERENCES submissions (id)
        )
    """)

    # Создание таблицы связи студентов и курсов
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_courses (
            student_id INTEGER NOT NULL,
            course_id INTEGER NOT NULL,
            enrolled_date TEXT DEFAULT CURRENT_DATE,
            PRIMARY KEY (student_id, course_id),
            FOREIGN KEY (student_id) REFERENCES students (id),
            FOREIGN KEY (course_id) REFERENCES courses (id)
        )
    """)

    conn.commit()
    conn.close()
    print("✅ База данных инициализирована")

# ========== ФУНКЦИИ ДЛЯ СТУДЕНТОВ ==========

def get_or_create_student(telegram_id, full_name=None, username=None):
    """Получает студента по telegram_id или создает нового"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM students WHERE telegram_id = ?",
        (telegram_id,)
    )
    student = cursor.fetchone()

    if student:
        conn.close()
        return dict(student), False

    if not full_name:
        full_name = f"User_{telegram_id}"

    cursor.execute("""
        INSERT INTO students (telegram_id, full_name, username, status, registration_date)
        VALUES (?, ?, ?, ?, ?)
    """, (telegram_id, full_name, username, 'active',
          datetime.now().strftime("%Y-%m-%d")))

    conn.commit()

    cursor.execute(
        "SELECT * FROM students WHERE telegram_id = ?",
        (telegram_id,)
    )
    new_student = cursor.fetchone()
    conn.close()

    return dict(new_student), True

def get_student_by_telegram_id(telegram_id):
    """Получение данных студента по Telegram ID"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM students WHERE telegram_id = ?",
        (telegram_id,)
    )
    student = cursor.fetchone()
    conn.close()
    if student:
        return dict(student)
    return None

def get_student_courses_count(student_id):
    """Получает количество курсов студента"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM student_courses
        WHERE student_id = ?
    """, (student_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_student_courses(student_id):
    """Получение списка курсов студента"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.* FROM courses c
        JOIN student_courses sc ON c.id = sc.course_id
        WHERE sc.student_id = ?
    """, (student_id,))
    courses = cursor.fetchall()
    conn.close()
    return [dict(course) for course in courses]

def get_lessons_for_student(student_id, start_date, end_date):
    """Получение уроков для студента за период"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Получаем курсы студента
    cursor.execute("SELECT course_id FROM student_courses WHERE student_id = ?", (student_id,))
    course_ids = [row[0] for row in cursor.fetchall()]

    if not course_ids:
        conn.close()
        return []

    placeholders = ','.join(['?'] * len(course_ids))
    query = f"""
        SELECT l.*, c.course_name
        FROM lessons l
        JOIN courses c ON l.course_id = c.id
        WHERE l.course_id IN ({placeholders})
        AND date(l.lesson_date) BETWEEN date(?) AND date(?)
        ORDER BY l.lesson_date
    """

    params = course_ids + [start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d")]
    cursor.execute(query, params)
    lessons = cursor.fetchall()
    conn.close()
    return [dict(lesson) for lesson in lessons]

def get_homeworks_with_status(student_id):
    """
    Получение домашних заданий студента с группировкой по статусам:
    - waiting_check: сдано, ожидает проверки
    - pending: не сдано, дедлайн в будущем
    - overdue: не сдано, дедлайн прошел
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Получаем все домашние задания студента
    cursor.execute("""
        SELECT 
            h.id,
            l.lesson_title,
            h.task_description,
            h.deadline,
            s.id as submission_id,
            s.status as submission_status,
            s.submission_date,
            g.id as grade_id
        FROM homeworks h
        JOIN lessons l ON h.lesson_id = l.id
        JOIN courses c ON l.course_id = c.id
        JOIN student_courses sc ON c.id = sc.course_id
        LEFT JOIN submissions s ON s.homework_id = h.id AND s.student_id = ?
        LEFT JOIN grades g ON g.submission_id = s.id
        WHERE sc.student_id = ?
    """, (student_id, student_id))

    all_homeworks = cursor.fetchall()
    conn.close()

    result = {
        'waiting_check': [],  # сдано, ожидает проверки
        'pending': [],        # не сдано, дедлайн в будущем
        'overdue': []         # не сдано, дедлайн прошел
    }

    now = datetime.now()

    for hw in all_homeworks:
        # Пропускаем проверенные (с оценкой)
        if hw['grade_id']:
            continue  # ← КЛЮЧЕВОЕ! Не добавляем проверенные

        deadline = datetime.strptime(hw['deadline'], "%Y-%m-%d %H:%M:%S")
        hw_dict = dict(hw)

        # ЕСЛИ ЕСТЬ СДАННАЯ РАБОТА, НО НЕТ ОЦЕНКИ - в waiting_check
        if hw['submission_id']:
            result['waiting_check'].append(hw_dict)

        # ЕСЛИ НЕТ СДАННОЙ РАБОТЫ
        else:
            if deadline > now:
                result['pending'].append(hw_dict)  # дедлайн в будущем
            else:
                result['overdue'].append(hw_dict)  # дедлайн прошел

    return result

def get_recent_grades(student_id, limit=10):
    """Получение последних оценок студента"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            l.lesson_title,
            g.grade,
            g.comment,
            g.review_date
        FROM grades g
        JOIN submissions s ON g.submission_id = s.id
        JOIN homeworks h ON s.homework_id = h.id
        JOIN lessons l ON h.lesson_id = l.id
        WHERE s.student_id = ?
        ORDER BY g.review_date DESC
        LIMIT ?
    """, (student_id, limit))
    grades = cursor.fetchall()
    conn.close()
    return [dict(grade) for grade in grades]

# ========== ФУНКЦИИ ДЛЯ НАПОМИНАНИЙ ==========

def get_upcoming_lessons(target_time):
    """
    Получение уроков, которые начнутся в указанное время (с учётом формата БД)
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Форматируем целевое время так, как оно хранится в БД
    target_str = target_time.strftime("%Y-%m-%d %H:%M:%S")

    # Ищем уроки, которые начнутся в эту минуту (игнорируем секунды)
    cursor.execute("""
        SELECT 
            l.id as lesson_id,
            l.lesson_title,
            l.lesson_date,
            l.meeting_link,
            c.id as course_id,
            c.course_name
        FROM lessons l
        JOIN courses c ON l.course_id = c.id
        WHERE strftime('%Y-%m-%d %H:%M', l.lesson_date) = strftime('%Y-%m-%d %H:%M', ?)
    """, (target_str,))

    lessons = cursor.fetchall()
    result = []

    for lesson in lessons:
        # Получаем всех студентов этого курса
        cursor.execute("""
            SELECT s.telegram_id, s.full_name
            FROM students s
            JOIN student_courses sc ON s.id = sc.student_id
            WHERE sc.course_id = ? AND s.status = 'active'
        """, (lesson['course_id'],))

        students = cursor.fetchall()

        if not students:
            continue  # пропускаем уроки без студентов

        # Форматируем время для сообщения
        lesson_time = datetime.strptime(lesson['lesson_date'], "%Y-%m-%d %H:%M:%S").strftime("%H:%M")

        result.append({
            'id': lesson['lesson_id'],
            'title': lesson['lesson_title'],
            'time': lesson_time,
            'link': lesson['meeting_link'] or 'Ссылка появится позже',
            'students': [dict(s) for s in students]
        })

    conn.close()
    return result

def get_deadline_reminders():
    """
    Получение студентов, у которых завтра дедлайн и работа ещё не сдана
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT 
            s.id as student_id,
            s.telegram_id,
            s.full_name as student_name,
            l.lesson_title,
            h.deadline
        FROM students s
        JOIN student_courses sc ON s.id = sc.student_id
        JOIN lessons l ON sc.course_id = l.course_id
        JOIN homeworks h ON l.id = h.lesson_id
        LEFT JOIN submissions sub ON h.id = sub.homework_id AND sub.student_id = s.id
        WHERE date(h.deadline) = ? 
        AND sub.id IS NULL
        AND s.status = 'active'
    """, (tomorrow,))

    reminders = cursor.fetchall()
    result = []

    for row in reminders:
        deadline_date = datetime.strptime(row['deadline'], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y")
        result.append({
            'telegram_id': row['telegram_id'],
            'student_name': row['student_name'],
            'lesson_title': row['lesson_title'],
            'deadline_date': deadline_date
        })

    conn.close()
    return result