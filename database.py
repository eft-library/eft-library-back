from time import perf_counter

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.engine.url import URL
import os
from dotenv import load_dotenv

from util.api_performance import current_request

load_dotenv()


class DataBaseConnector:
    Base = declarative_base()

    url_object = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        database=os.getenv("DB_NAME"),
        port=os.getenv("DB_PORT"),
        query={"application_name": "eft-backend-legacy"},
    )

    engine = create_engine(
        url_object,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )

    SessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )


class Database:
    Base = declarative_base()

    url_object = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        database=os.getenv("V3_DB_NAME"),
        port=os.getenv("DB_PORT"),
        query={"application_name": "eft-backend"},
    )

    engine = create_engine(
        url_object,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )

    SessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )


@event.listens_for(Database.engine, "before_cursor_execute")
def start_query_timing(conn, cursor, statement, parameters, context, executemany):
    stats = current_request.get()
    if stats is not None:
        stats.db_queries += 1
        context.api_query_timing = (stats, perf_counter())


def _record_query_timing(context):
    timing = getattr(context, "api_query_timing", None)
    if timing is not None:
        stats, started_at = timing
        stats.db_ms += (perf_counter() - started_at) * 1000
        del context.api_query_timing


@event.listens_for(Database.engine, "after_cursor_execute")
def finish_query_timing(conn, cursor, statement, parameters, context, executemany):
    _record_query_timing(context)


@event.listens_for(Database.engine, "handle_error")
def finish_failed_query_timing(error):
    _record_query_timing(error.execution_context)
