"""Search a saved index. Every message pays for these imports in the hook, so this module stays small."""
import sqlite3
import sys
from array import array
from heapq import nlargest

from .text import tokens

INDEX_VERSION = 2


def open_index(path):
    """Open an index file; the caller has checked that it exists. Raises ValueError on a wrong version or file."""
    db = sqlite3.connect(path)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError:
        version = None
    if version != INDEX_VERSION:
        db.close()
        raise ValueError(f"{path} is not a version {INDEX_VERSION} index; run `rms index` again")
    return db


def search(db, query, k=5):
    """Top-k skills for a request: [(name, description, path, score)]. Repeated words in the request count once."""
    if not db.in_transaction:
        db.execute("BEGIN")  # one read lock for all lookups; locking the file for each word is slow on Windows
    total = [0.0] * db.execute("SELECT count(*) FROM skills").fetchone()[0]
    for term in dict.fromkeys(tokens(query)):
        row = db.execute("SELECT docs, scores FROM terms WHERE term = ?", (term,)).fetchone()
        if row:
            for d, s in zip(unblob("I", row[0]), unblob("f", row[1])):
                total[d] += s
    hits = nlargest(k, ((s, -d) for d, s in enumerate(total) if s > 0))
    get = "SELECT name, description, path FROM skills WHERE id = ?"
    out = [(*db.execute(get, (-d,)).fetchone(), s) for s, d in hits]
    db.rollback()  # nothing was written; this only releases the lock
    return out


def blob(typecode, values):
    a = array(typecode, values)
    if sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()


def unblob(typecode, data):
    a = array(typecode)
    a.frombytes(data)
    if sys.byteorder == "big":
        a.byteswap()
    return a
