from langgraph.checkpoint.postgres import PostgresSaver
import os

DB_URI = os.getenv("DATABASE_URL")

def get_checkpointer():
    if not DB_URI:
        raise ValueError("DATABASE_URL is not configured")

    return PostgresSaver.from_conn_string(DB_URI)