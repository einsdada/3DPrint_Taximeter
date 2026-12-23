from django.db import migrations


KEEP_COLOR_NAMES = ("曜石黑", "象牙白")
COLOR_HEX_BY_NAME = {
    "曜石黑": "#1F2328",
    "象牙白": "#F5F0DF",
}


def trim_default_materials(apps, schema_editor):
    Material = apps.get_model("taximeter", "Material")
    ColorInventory = apps.get_model("taximeter", "MaterialColorInventory")
    PrintOrder = apps.get_model("taximeter", "PrintOrder")

    pla = Material.objects.filter(name="PLA").first()
    if pla is None:
        return

    for material in Material.objects.exclude(pk=pla.pk):
        if PrintOrder.objects.filter(material_id=material.pk).exists():
            if material.is_active:
                material.is_active = False
                material.save(update_fields=["is_active", "updated_at"])
        else:
            material.delete()

    ColorInventory.objects.filter(material_id=pla.pk).exclude(
        color__in=KEEP_COLOR_NAMES
    ).delete()
    for color_name in KEEP_COLOR_NAMES:
        ColorInventory.objects.get_or_create(
            material_id=pla.pk,
            color=color_name,
            defaults={"color_hex": COLOR_HEX_BY_NAME[color_name]},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("taximeter", "0010_printorder_completed_at"),
    ]

    operations = [
        migrations.RunPython(trim_default_materials, migrations.RunPython.noop),
    ]
