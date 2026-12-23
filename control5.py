import asyncio
import logging
import os
import random
import sqlite3
from contextlib import closing

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup, User)
from dotenv import load_dotenv

QUESTIONS = [
    ("Какой тип данных вернёт input() в Python?", ["str", "int", "float", "bool"]),
    ("Что выведет print(10 // 3)?", ["3", "3.33", "1", "4"]),
    ("Что выведет print(10 % 3)?", ["1", "3", "0", "3.33"]),
    ("Что выведет print(2 ** 3)?", ["8", "6", "9", "5"]),
    ("Какая структура данных неизменяемая?", ["tuple", "list", "dict", "set"]),
    ("Каким словом объявляют функцию в Python?", ["def", "func", "function", "lambda"]),
    ("Какой метод добавляет элемент в конец списка?", ["append()", "add()", "push()", "extend_one()"]),
    ("Как получить длину списка a?", ["len(a)", "a.length", "a.size()", "count(a)"]),
    ("Какая коллекция хранит только уникальные элементы?", ["set", "list", "tuple", "str"]),
    ("Что означает ООП?", ["Объектно-ориентированное программирование",
                           "Общий алгоритм программы",
                           "Основы обработки процессов",
                           "Оператор обхода последовательности"]),
    ("Как называется метод-конструктор класса?", ["__init__", "__new_object__", "__start__", "constructor"]),
    ("Какой командой сохранить изменения в истории Git?", ["git commit", "git add", "git push", "git save"]),
    ("Какая команда Git отправляет коммиты на сервер?", ["git push", "git pull", "git clone", "git init"]),
    ("Какая SQL-команда получает данные из таблицы?", ["SELECT", "INSERT", "UPDATE", "DELETE"]),
    ("Какая SQL-команда добавляет новую запись?", ["INSERT", "SELECT", "CREATE", "ALTER"]),
    ("Что задаёт PRIMARY KEY?", ["Уникальный идентификатор записи", "Пароль базы данных",
                                 "Порядок столбцов", "Имя таблицы"]),
    ("Какая команда Linux показывает содержимое папки?", ["ls", "cd", "pwd", "rm"]),
    ("Какая команда Linux показывает текущую папку?", ["pwd", "ls", "mkdir", "cat"]),
    ("Что делает команда mkdir?", ["Создаёт папку", "Удаляет файл", "Переименовывает файл", "Меняет права"]),
    ("Какой бот в Telegram выдаёт токен?", ["@BotFather", "@TokenBot", "@TelegramBot", "@BotCreator"]),
    ("Что такое FSM?", ["Машина состояний", "Формат хранения файлов",
                        "Менеджер пакетов", "Сервер базы данных"]),
    ("Каким словом вызывают асинхронную функцию и ждут результат?", ["await", "async", "yield", "return"]),
    ("Что такое HTTP-код 404?", ["Страница не найдена", "Успешный запрос",
                                 "Ошибка сервера", "Доступ запрещён"]),
    ("Какой блок перехватывает исключения?", ["except", "catch", "finally", "raise"]),
    ("Какой командой устанавливают библиотеки Python?", ["pip install", "npm install",
                                                         "apt python", "python get"]),
]

DB_NAME = "quiz.db"


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_NAME)


def init_db() -> None:
    with closing(_connect()) as con, con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id   INTEGER PRIMARY KEY,
                username  TEXT,
                full_name TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS results (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL REFERENCES users(user_id),
                correct    INTEGER NOT NULL,
                total      INTEGER NOT NULL,
                score      INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


def save_user(user_id: int, username: str | None, full_name: str) -> None:
    with closing(_connect()) as con, con:
        con.execute(
            """
            INSERT INTO users (user_id, username, full_name) VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name
            """,
            (user_id, username, full_name),
        )


def save_result(user_id: int, correct: int, total: int, score: int) -> None:
    with closing(_connect()) as con, con:
        con.execute(
            "INSERT INTO results (user_id, correct, total, score) VALUES (?, ?, ?, ?)",
            (user_id, correct, total, score),
        )


def get_stats(user_id: int) -> dict | None:
    with closing(_connect()) as con:
        games, best = con.execute(
            "SELECT COUNT(*), MAX(score) FROM results WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not games:
            return None
        correct, total, score = con.execute(
            "SELECT correct, total, score FROM results WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    return {"games": games, "best": best, "correct": correct, "total": total, "score": score}


START_GAME = "Начать игру"
MY_RESULT = "Мой результат"
HELP = "Помощь"

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=START_GAME)],
        [KeyboardButton(text=MY_RESULT), KeyboardButton(text=HELP)],
    ],
    resize_keyboard=True,
)

play_again = InlineKeyboardMarkup(
    inline_keyboard=[[InlineKeyboardButton(text="Играть заново", callback_data="again")]]
)


def answers_keyboard(number: int, options: list[str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=option, callback_data=f"answer:{number}:{i}")]
            for i, option in enumerate(options)
        ]
    )


QUESTIONS_PER_GAME = 10

router = Router()


class Quiz(StatesGroup):
    answering = State()


def remember(user: User) -> None:
    save_user(user.id, user.username, user.full_name)


def make_game() -> list[dict]:
    game = []
    for text, options in random.sample(QUESTIONS, QUESTIONS_PER_GAME):
        shuffled = random.sample(options, len(options))
        game.append({"text": text, "options": shuffled, "right": shuffled.index(options[0])})
    return game


async def send_question(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    number = data["number"]
    question = data["game"][number]
    await message.answer(
        f"Вопрос {number + 1}/{QUESTIONS_PER_GAME}\n\n{question['text']}",
        reply_markup=answers_keyboard(number, question["options"]),
        parse_mode=None,
    )


async def start_game(message: Message, state: FSMContext, user: User) -> None:
    remember(user)
    await state.set_state(Quiz.answering)
    await state.set_data({"game": make_game(), "number": 0, "correct": 0})
    await send_question(message, state)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    remember(message.from_user)
    await message.answer(
        f"Привет, {message.from_user.first_name}! Это бот «Викторина».\n"
        f"Нажми «{START_GAME}», чтобы ответить на {QUESTIONS_PER_GAME} вопросов.",
        reply_markup=main_menu,
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer("Сейчас нет активной игры.", reply_markup=main_menu)
        return
    await state.clear()
    await message.answer("Игра остановлена. Результат не сохранён.", reply_markup=main_menu)


@router.message(F.text == START_GAME)
async def on_start_game(message: Message, state: FSMContext) -> None:
    await start_game(message, state, message.from_user)


@router.callback_query(F.data == "again")
async def on_play_again(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if await state.get_state() == Quiz.answering:
        return
    await start_game(callback.message, state, callback.from_user)


@router.message(F.text == MY_RESULT)
async def on_my_result(message: Message) -> None:
    stats = get_stats(message.from_user.id)
    if stats is None:
        await message.answer("У тебя пока нет завершённых игр.")
        return
    await message.answer(
        f"Последняя игра: {stats['correct']} из {stats['total']} правильных, "
        f"баллов: {stats['score']}\n"
        f"Лучший результат: {stats['best']}\n"
        f"Всего игр: {stats['games']}"
    )


@router.message(F.text == HELP)
@router.message(Command("help"))
async def on_help(message: Message) -> None:
    await message.answer(
        f"Правила: {QUESTIONS_PER_GAME} случайных вопросов, по 4 варианта ответа. "
        "За каждый правильный ответ — 1 балл.\n\n"
        "/start — запустить бота\n"
        "/cancel — остановить игру\n"
        "/help — помощь"
    )


@router.callback_query(Quiz.answering, F.data.startswith("answer:"))
async def on_answer(callback: CallbackQuery, state: FSMContext) -> None:
    _, number, choice = callback.data.split(":")
    data = await state.get_data()
    if int(number) != data["number"]:
        await callback.answer("На этот вопрос ты уже ответил.")
        return

    question = data["game"][data["number"]]
    right_text = question["options"][question["right"]]
    is_right = int(choice) == question["right"]
    correct = data["correct"] + is_right
    next_number = data["number"] + 1
    await state.update_data(number=next_number, correct=correct)

    await callback.answer()
    verdict = "✅ Правильно!" if is_right else f"❌ Неправильно. Правильный ответ: {right_text}"
    await callback.message.edit_text(
        f"{question['text']}\n\nТвой ответ: {question['options'][int(choice)]}\n{verdict}",
        parse_mode=None,
    )

    if next_number < QUESTIONS_PER_GAME:
        await send_question(callback.message, state)
        return

    score = correct
    save_result(callback.from_user.id, correct, QUESTIONS_PER_GAME, score)
    await state.clear()
    await callback.message.answer(
        f"🏁 Игра окончена!\n"
        f"Правильных ответов: {correct} из {QUESTIONS_PER_GAME}\n"
        f"Набрано баллов: {score}",
        reply_markup=play_again,
    )


@router.callback_query(F.data.startswith("answer:"))
async def on_old_answer(callback: CallbackQuery) -> None:
    await callback.answer(f"Эта игра уже не активна. Нажми «{START_GAME}».", show_alert=True)


@router.message()
async def on_other(message: Message, state: FSMContext) -> None:
    if await state.get_state() == Quiz.answering:
        await message.answer("Выбери вариант кнопкой под вопросом или напиши /cancel.")
    else:
        await message.answer("Выбери действие в меню.", reply_markup=main_menu)


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage(), events_isolation=SimpleEventIsolation())
    dp.include_router(router)
    return dp


async def main() -> None:
    load_dotenv()
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit("Нет токена: создай файл .env со строкой BOT_TOKEN=...")
    logging.basicConfig(level=logging.INFO)
    init_db()
    await create_dispatcher().start_polling(Bot(token))


if __name__ == "__main__":
    asyncio.run(main())