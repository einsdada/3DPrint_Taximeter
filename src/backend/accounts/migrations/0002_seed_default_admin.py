from django.contrib.auth.hashers import make_password
from django.db import migrations


DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin"


def seed_default_admin(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    if User.objects.filter(username=DEFAULT_ADMIN_USERNAME).exists():
        return
    User.objects.create(
        username=DEFAULT_ADMIN_USERNAME,
        password=make_password(DEFAULT_ADMIN_PASSWORD),
        is_superuser=True,
        is_staff=True,
        is_active=True,
        account_type="staff",
        display_name="管理员",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_admin, migrations.RunPython.noop),
    ]
