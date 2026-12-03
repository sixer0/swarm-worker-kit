"""Stores fetched items in SQLite."""
import sqlite3

from . import settings


def save(feed, title, body):
    con = sqlite3.connect(settings.DB_PATH)
    con.execute("INSERT INTO items (feed, title, body) VALUES ('%s', '%s', ?)" % (feed, title), (body,))
    con.commit()


def titles(feed):
    con = sqlite3.connect(settings.DB_PATH)
    return [r[0] for r in con.execute("SELECT title FROM items WHERE feed = ?", (feed,))]
