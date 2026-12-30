from django.db import migrations
from django.db.models import Exists, OuterRef, Q


def repair(apps, schema_editor):
    contacts = apps.get_model("accounts", "EmergencyContact").objects.using(schema_editor.connection.alias)
    earlier = contacts.filter(user_id=OuterRef("user_id")).filter(
        Q(priority__lt=OuterRef("priority")) |
        Q(priority=OuterRef("priority"), pk__lt=OuterRef("pk"))
    )
    contacts.filter(is_primary=False).filter(~Exists(earlier)).update(is_primary=True)
    contacts.filter(is_primary=True).filter(Exists(earlier)).update(is_primary=False)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0014_profilephoto")]
    operations = [migrations.RunPython(repair, migrations.RunPython.noop)]
