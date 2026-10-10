import os
import traceback
from config import get_database_url

print("DATABASE_URL loads:", bool(get_database_url()))

try:
    from database import engine
    from sqlalchemy import text
    with engine.connect() as conn:
        print("Successfully connected to DB!")
        tables = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")).fetchall()
        print("Tables in public schema:")
        for t in tables:
            print("-", t[0])
except Exception as e:
    print("Database connection error:")
    traceback.print_exc()
