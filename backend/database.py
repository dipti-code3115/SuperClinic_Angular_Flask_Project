import os
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "localhost"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
    "database": os.getenv("MYSQL_DATABASE", "clinic_db"),
    "autocommit": False,
}

def get_connection():
    return mysql.connector.connect(**DB_CONFIG)

@contextmanager
def db_cursor(dictionary=True):
    connection = get_connection()
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield connection, cursor
    finally:
        cursor.close()
        connection.close()

def health_check():
    try:
        with db_cursor() as (_, cursor):
            cursor.execute("SELECT 1 AS ok")
            return cursor.fetchone()["ok"] == 1
    except Error:
        return False
