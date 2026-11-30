import sqlite3

from config import DATABASE


def get_connection():
    """Return a SQLite connection using the application's existing database."""
    return sqlite3.connect(DATABASE)
