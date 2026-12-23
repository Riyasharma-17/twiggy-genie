import os
import psycopg
from psycopg.rows import dict_row


def connect():
    """One transaction per `with` block: commits on success, rolls back on error."""
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)
