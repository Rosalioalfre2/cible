import django.db.models.functions.text
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_migrate_organization_slug_estado_domain"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="historicalorganization",
            name="activo",
        ),
        migrations.RemoveField(
            model_name="organization",
            name="activo",
        ),
        migrations.AlterField(
            model_name="historicalorganization",
            name="slug",
            field=models.SlugField(blank=True, max_length=80, verbose_name="Slug"),
        ),
        migrations.AlterField(
            model_name="organization",
            name="slug",
            field=models.SlugField(blank=True, max_length=80, unique=True, verbose_name="Slug"),
        ),
        migrations.AddConstraint(
            model_name="organization",
            constraint=models.CheckConstraint(
                condition=models.Q(("slug", ""), _negated=True),
                name="org_slug_no_vacio",
            ),
        ),
        migrations.AddConstraint(
            model_name="organization",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("slug"),
                name="uniq_org_slug_lower",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("organizacion__isnull", False), ("is_superuser", True), _connector="OR"
                ),
                name="user_sin_organizacion_solo_superuser",
            ),
        ),
    ]
