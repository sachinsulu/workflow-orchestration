"""Identify transient SQLite contention without masking other database errors."""
import logging
import sqlite3
from contextlib import contextmanager

from django.db import OperationalError, connection, transaction


def is_sqlite_lock(error):
    if connection.vendor != "sqlite":
        return False
    code = getattr(error.__cause__, "sqlite_errorcode", None)
    if code is not None:
        return (code & 0xff) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    return str(error).lower() in {"database is locked", "database table is locked"}


class WriteBusy(Exception):
    pass


@contextmanager
def recoverable_write(operation):
    try:
        with transaction.atomic():
            yield
    except OperationalError as error:
        if not is_sqlite_lock(error):
            raise
        logging.getLogger("workflow.writes").warning("SQLite lock during %s, rolled back", operation)
        raise WriteBusy("Database busy. No changes were saved. Please retry.") from error
