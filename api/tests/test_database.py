import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from database import Base, create_sqlite_engine

def test_readonly_engine_reads_while_a_write_is_running(tmp_path):
    # Arrange
    path = str(tmp_path / "test.db")
    engine, readonly_engine = create_sqlite_engine(path), create_sqlite_engine(path, readonly=True)
    Base.metadata.create_all(engine)
    insert = text("INSERT INTO users (user_id, app_id, first_seen) VALUES ('user', 'app', '')")
    count = text("SELECT count(*) FROM users")

    # Act
    with engine.connect() as writer, readonly_engine.connect() as reader:
        writer.execute(insert)
        during_write = reader.execute(count).scalar()
        writer.commit()
        after_commit = reader.execute(count).scalar()

    # Assert
    assert during_write == 0
    assert after_commit == 1

def test_readonly_engine_works_without_a_writer_and_cannot_write(tmp_path):
    # Arrange
    path = str(tmp_path / "test.db")
    engine = create_sqlite_engine(path)
    Base.metadata.create_all(engine)
    engine.dispose()

    # Act / Assert
    with create_sqlite_engine(path, readonly=True).connect() as reader:
        assert reader.execute(text("SELECT count(*) FROM users")).scalar() == 0
        with pytest.raises(OperationalError, match="readonly"):
            reader.execute(text("DELETE FROM users"))
