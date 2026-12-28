import os
from threading import Lock

from dotenv import load_dotenv
from psycopg_pool import ConnectionPool
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL not found in environment")

_pool = None
_checkpointer = None
_lock = Lock()


def get_checkpointer() -> PostgresSaver:
    """
    Return a shared PostgreSQL checkpointer.

    Initializes the connection pool and checkpoint tables
    only once per application process.
    """
    global _pool, _checkpointer

    if _checkpointer is not None:
        return _checkpointer

    with _lock:
        if _checkpointer is None:
            _pool = ConnectionPool(
                conninfo=DATABASE_URL,
                min_size=1,
                max_size=5,
                kwargs={"autocommit": True},
                open=False,
            )

            _pool.open(wait=True)

            _checkpointer = PostgresSaver(_pool)
            _checkpointer.setup()

    return _checkpointer