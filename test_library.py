import unittest
from main import Book, AudioBook, linear_search, LibraryDB


class TestLibrary(unittest.TestCase):

    def test_validate_year(self):
        self.assertTrue(Book.validate_year(2000))
        self.assertFalse(Book.validate_year(3000))

    def test_eq_by_title(self):
        self.assertEqual(Book("A", "x", 2000), Book("a", "y", 1999))

    def test_linear_search_counts_checks(self):
        books = [Book("A", "x", 2000), Book("B", "y", 2001), Book("C", "z", 2002)]
        found, checks = linear_search(books, "C")
        self.assertEqual(found.title, "C")
        self.assertEqual(checks, 3)
        found, checks = linear_search(books, "Z")
        self.assertIsNone(found)
        self.assertEqual(checks, 3)

    def test_database_add_and_delete(self):
        db = LibraryDB(":memory:")
        book_id = db.add_book(AudioBook("Book", "Author", 2010, 120))
        self.assertEqual(len(db.get_all()), 1)
        self.assertTrue(db.delete_book(book_id))
        self.assertEqual(len(db.get_all()), 0)


if __name__ == "__main__":
    unittest.main()
