from importlib import import_module

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_repair_migration_restores_missing_user_department_column():
    migration = import_module(
        "migrations.versions.7c3a91e4b26d_repair_user_department_column"
    )
    engine = create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE departments (id INTEGER PRIMARY KEY)"
            )
            connection.exec_driver_sql(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name VARCHAR(120) NOT NULL,
                    email VARCHAR(255) NOT NULL,
                    hashed_password VARCHAR(255) NOT NULL,
                    role VARCHAR(20) NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL,
                    custom_role_id INTEGER
                )
                """
            )
            connection.execute(
                text(
                    """
                    INSERT INTO users (
                        id, full_name, email, hashed_password, role,
                        is_active, created_at
                    ) VALUES (
                        1, 'Existing Admin', 'admin@example.invalid',
                        'password-hash', 'admin', 1, '2026-01-01'
                    )
                    """
                )
            )

            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.upgrade()

        inspector = inspect(engine)
        user_columns = {
            column["name"] for column in inspector.get_columns("users")
        }
        assert "department_id" in user_columns
        assert "ix_users_department_id" in {
            index["name"] for index in inspector.get_indexes("users")
        }
        assert "fk_users_department_id_departments" in {
            foreign_key.get("name")
            for foreign_key in inspector.get_foreign_keys("users")
        }

        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT id, email, role, department_id FROM users"
                )
            ).one()
        assert row == (1, "admin@example.invalid", "admin", None)
    finally:
        engine.dispose()
