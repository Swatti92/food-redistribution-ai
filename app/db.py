
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row


# Always load the .env file from the project root.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


def get_connection():
    password = os.getenv("DB_PASSWORD", "").strip()

    if not password:
        raise RuntimeError("DB_PASSWORD is missing from the project .env file")

    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost").strip(),
        port=os.getenv("DB_PORT", "5432").strip(),
        dbname=os.getenv("DB_NAME", "food_rescue").strip(),
        user=os.getenv("DB_USER", "postgres").strip(),
        password=password,
        row_factory=dict_row,
    )
