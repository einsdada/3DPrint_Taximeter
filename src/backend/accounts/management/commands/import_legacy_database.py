from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection


BUSINESS_TABLES = (
    "material_management_material",
    "material_management_color_inventory",
    "pricing_rule",
    "order_management_print_order",
    "order_management_order_attachment",
)


class Command(BaseCommand):
    help = "将使用 auth.User 的旧 SQLite 数据导入已经完成新迁移的数据库。"

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True, help="旧 db.sqlite3 的绝对路径")

    def handle(self, *args, **options):
        source = Path(options["source"]).resolve()
        destination = Path(connection.settings_dict["NAME"]).resolve()
        if not source.is_file():
            raise CommandError(f"旧数据库不存在：{source}")
        if source == destination:
            raise CommandError("源数据库和目标数据库不能相同。")

        connection.ensure_connection()
        raw = connection.connection
        raw.execute("PRAGMA foreign_keys = OFF")
        raw.execute("ATTACH DATABASE ? AS legacy", (str(source),))
        try:
            source_tables = {
                row[0] for row in raw.execute(
                    "SELECT name FROM legacy.sqlite_master WHERE type='table'"
                )
            }
            if "auth_user" not in source_tables:
                raise CommandError("源数据库不是使用 Django 默认用户表的旧数据库。")

            raw.execute("DELETE FROM accounts_user")
            raw.execute(
                """
                INSERT INTO accounts_user (
                    id, password, last_login, is_superuser, username, first_name, last_name,
                    email, is_staff, is_active, date_joined, display_name, phone,
                    account_type, must_change_password, updated_at
                )
                SELECT
                    id, password, last_login, is_superuser, username, first_name, last_name,
                    NULLIF(email, ''), is_staff, is_active, date_joined, '', NULL,
                    'staff', 0, COALESCE(last_login, date_joined, CURRENT_TIMESTAMP)
                FROM legacy.auth_user
                """
            )

            for table in reversed(BUSINESS_TABLES):
                raw.execute(f'DELETE FROM "{table}"')
            for table in BUSINESS_TABLES:
                if table not in source_tables:
                    continue
                destination_columns = [
                    row[1] for row in raw.execute(f'PRAGMA main.table_info("{table}")')
                ]
                source_columns = {
                    row[1] for row in raw.execute(f'PRAGMA legacy.table_info("{table}")')
                }
                columns = [column for column in destination_columns if column in source_columns]
                quoted = ", ".join(f'"{column}"' for column in columns)
                raw.execute(
                    f'INSERT INTO "{table}" ({quoted}) SELECT {quoted} FROM legacy."{table}"'
                )
            raw.commit()
            violations = list(raw.execute("PRAGMA foreign_key_check"))
            if violations:
                raise CommandError(f"导入后存在外键错误：{violations[:5]}")
        finally:
            raw.execute("DETACH DATABASE legacy")
            raw.execute("PRAGMA foreign_keys = ON")

        counts = {
            table: raw.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in BUSINESS_TABLES
        }
        user_count = raw.execute("SELECT COUNT(*) FROM accounts_user").fetchone()[0]
        self.stdout.write(self.style.SUCCESS(f"导入完成：用户 {user_count}，业务数据 {counts}"))
