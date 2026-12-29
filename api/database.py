from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker

DATABASE_PATH = "./database.db"
BUSY_TIMEOUT_SECONDS = 5

def create_sqlite_engine(path: str, readonly: bool = False) -> Engine:
    url = f"sqlite:///file:{path}?mode=ro&uri=true" if readonly else f"sqlite:///{path}"
    new_engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": BUSY_TIMEOUT_SECONDS},
        hide_parameters=True
    )
    if not readonly:
        event.listen(new_engine, "connect", _configure_connection)
    return new_engine

def _configure_connection(connection, _):
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA foreign_keys = ON")

engine = create_sqlite_engine(DATABASE_PATH)
readonly_engine = create_sqlite_engine(DATABASE_PATH, readonly=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
ReadonlySessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=readonly_engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_readonly_db():
    db = ReadonlySessionLocal()
    try:
        yield db
    finally:
        db.close()
