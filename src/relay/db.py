import duckdb
from platformdirs import user_data_path

from relay.constant import APP

_data_path = user_data_path(APP)


def get_conn():
    _data_path.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(_data_path / "db.duck")


def db_init():
    conn = None
    try:
        conn = get_conn()
        conn.execute("CREATE SEQUENCE IF NOT EXISTS workflow_id_seq START 1")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workflows (
                workflow_id   INTEGER PRIMARY KEY DEFAULT nextval('workflow_id_seq'),
                workflow_name VARCHAR UNIQUE NOT NULL,
                definition    JSON NOT NULL
            )
        """)
        return True, None
    except Exception as e:
        return False, e
    finally:
        if conn is not None:
            conn.close()
