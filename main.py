"""Итоговая контрольная: Система учёта книг в библиотеке (ООП + SQLite3)."""
from abc import ABC, abstractmethod
import sqlite3
from datetime import date

DB_NAME = "library.db"


# ---------- 5. Декоратор ----------
def log_execution(func):
    """Выводит сообщение перед выполнением функции."""

    def wrapper(*args, **kwargs):
        print(f"[LOG] Выполнение метода: {func.__name__}")
        return func(*args, **kwargs)

    return wrapper


# ---------- 4. Mixin ----------
class JsonExportMixin:
    """Преобразует информацию об объекте в словарь."""

    def to_dict(self):
        result = {}
        for key, value in self.__dict__.items():
            # '_Book__title' -> 'title', '_AudioBook__duration' -> 'duration'
            clean_key = key.split("__")[-1].lstrip("_")
            result[clean_key] = value
        return result


# ---------- 2. Абстракция ----------
class LibraryItem(ABC):
    def __init__(self, title):
        self.__title = None
        self.title = title  # идёт через setter (проверка)

    # Инкапсуляция: приватный атрибут + @property
    @property
    def title(self):
        return self.__title

    @title.setter
    def title(self, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Название должно быть непустой строкой")
        self.__title = value.strip()

    @abstractmethod
    def get_info(self):
        pass


# ---------- 1, 3. Book ----------
class Book(JsonExportMixin, LibraryItem):
    def __init__(self, title: str, author: str, year: int):
        super().__init__(title)
        self.author = author
        self.year = year

    @property
    def year(self):
        return self.__year

    @year.setter
    def year(self, value):
        if not self.validate_year(value):
            raise ValueError(f"Неверный год выпуска: {value}")
        self.__year = value

    @staticmethod
    def validate_year(year):
        return isinstance(year, int) and 0 < year <= date.today().year

    @classmethod
    def from_data(cls, data: dict):
        """Создание книги из готового набора данных (словаря)."""
        return cls(data["title"], data["author"], data["year"])

    def get_info(self):
        return f"Книга: «{self.title}», автор: {self.author}, год: {self.year}"

    def __str__(self):
        return self.get_info()

    def __eq__(self, other):
        if not isinstance(other, Book):
            return NotImplemented
        return self.title.lower() == other.title.lower()

    def __hash__(self):
        return hash(self.title.lower())


class AudioBook(Book):
    def __init__(self, title: str, author: str, year: int, duration: int):
        super().__init__(title, author, year)
        self.duration = duration  # длительность в минутах

    @classmethod
    def from_data(cls, data: dict):
        return cls(data["title"], data["author"], data["year"], data["duration"])

    def get_info(self):
        return (f"Аудиокнига: «{self.title}», автор: {self.author}, "
                f"год: {self.year}, длительность: {self.duration} мин")


# ---------- 6. Алгоритм поиска ----------
def linear_search(books, title):
    """Линейный поиск книги по названию.
    Возвращает (найденная книга или None, количество проверок).

    Почему O(n): в худшем случае (книги нет в списке или она последняя)
    мы сравним название с каждым из n элементов. Количество операций
    растёт прямо пропорционально размеру списка: 10 книг -> до 10 проверок,
    1000 книг -> до 1000 проверок.
    """
    checks = 0
    for book in books:
        checks += 1
        if book.title.lower() == title.strip().lower():
            return book, checks
    return None, checks


# ---------- 7. SQLite3 ----------
class LibraryDB:
    def __init__(self, db_name=DB_NAME):
        self.conn = sqlite3.connect(db_name)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS books (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   title TEXT NOT NULL,
                   author TEXT NOT NULL,
                   year INTEGER NOT NULL,
                   duration INTEGER          -- NULL для обычной книги
               )"""
        )
        self.conn.commit()

    @log_execution
    def add_book(self, book):
        duration = getattr(book, "duration", None)
        cur = self.conn.execute(
            "INSERT INTO books (title, author, year, duration) VALUES (?, ?, ?, ?)",
            (book.title, book.author, book.year, duration),
        )
        self.conn.commit()
        return cur.lastrowid

    @log_execution
    def get_all(self):
        """Возвращает список кортежей (id, объект Book/AudioBook)."""
        rows = self.conn.execute(
            "SELECT id, title, author, year, duration FROM books ORDER BY id"
        ).fetchall()
        result = []
        for id_, title, author, year, duration in rows:
            data = {"title": title, "author": author, "year": year}
            if duration is None:
                result.append((id_, Book.from_data(data)))
            else:
                data["duration"] = duration
                result.append((id_, AudioBook.from_data(data)))
        return result

    @log_execution
    def update_book(self, book_id, title, author, year, duration=None):
        cur = self.conn.execute(
            "UPDATE books SET title=?, author=?, year=?, duration=? WHERE id=?",
            (title, author, year, duration, book_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    @log_execution
    def delete_book(self, book_id):
        cur = self.conn.execute("DELETE FROM books WHERE id=?", (book_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def close(self):
        self.conn.close()


# ---------- Консольный интерфейс ----------
def input_int(prompt):
    while True:
        try:
            return int(input(prompt))
        except ValueError:
            print("Введите целое число.")


def ask_book(old=None):
    """Запрашивает данные книги, возвращает объект Book/AudioBook."""
    while True:
        try:
            title = input("Название: ")
            author = input("Автор: ")
            year = input_int("Год выпуска: ")
            is_audio = input("Это аудиокнига? (д/н): ").strip().lower() == "д"
            if is_audio:
                return AudioBook(title, author, year, input_int("Длительность (мин): "))
            return Book(title, author, year)
        except ValueError as e:
            print(f"Ошибка: {e}. Попробуйте снова.")


def show_books(db):
    books = db.get_all()
    if not books:
        print("Библиотека пуста.")
        return
    for id_, book in books:
        print(f"{id_}. {book}")


def main():
    db = LibraryDB()
    menu = (
        "\n=== Библиотека ===\n"
        "1. Добавить книгу\n"
        "2. Показать все книги\n"
        "3. Найти книгу по названию\n"
        "4. Изменить книгу\n"
        "5. Удалить книгу\n"
        "6. Экспорт книги в словарь (to_dict)\n"
        "0. Выход"
    )
    while True:
        print(menu)
        choice = input("Выбор: ").strip()
        if choice == "1":
            book = ask_book()
            print(f"Добавлено, id = {db.add_book(book)}")
        elif choice == "2":
            show_books(db)
        elif choice == "3":
            title = input("Название для поиска: ")
            books = [b for _, b in db.get_all()]
            found, checks = linear_search(books, title)
            print(found if found else "Книга не найдена.")
            print(f"Количество проверок: {checks} из {len(books)}")
        elif choice == "4":
            show_books(db)
            book_id = input_int("id книги для изменения: ")
            book = ask_book()
            ok = db.update_book(book_id, book.title, book.author, book.year,
                                getattr(book, "duration", None))
            print("Изменено." if ok else "Книга с таким id не найдена.")
        elif choice == "5":
            show_books(db)
            ok = db.delete_book(input_int("id книги для удаления: "))
            print("Удалено." if ok else "Книга с таким id не найдена.")
        elif choice == "6":
            show_books(db)
            book_id = input_int("id книги: ")
            for id_, book in db.get_all():
                if id_ == book_id:
                    print(book.to_dict())
                    break
            else:
                print("Книга не найдена.")
        elif choice == "0":
            db.close()
            print("До свидания!")
            break
        else:
            print("Неверный пункт меню.")


if __name__ == "__main__":
    main()
