import logging
import os
import traceback
from config import get_database_url

logger = logging.getLogger(__name__)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    logger.info("DATABASE_URL loads: %s", bool(get_database_url()))

    try:
        from database import engine
        from sqlalchemy import text
        with engine.connect() as conn:
            logger.info("Successfully connected to DB!")
            tables = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")).fetchall()
            logger.info("Tables in public schema:")
            for t in tables:
                logger.info("- %s", t[0])
    except Exception as e:
        logger.error("Database connection error: %s", e, exc_info=True)

