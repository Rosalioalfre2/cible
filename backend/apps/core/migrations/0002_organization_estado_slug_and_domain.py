import re

import django.core.validators
import django.db.models.deletion
import django.db.models.functions.text
import simple_history.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="HistoricalOrganizationDomain",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        auto_created=True, blank=True, db_index=True, verbose_name="ID"
                    ),
                ),
                (
                    "dominio",
                    models.CharField(
                        db_index=True,
                        max_length=255,
                        validators=[
                            django.core.validators.RegexValidator(
                                flags=re.RegexFlag["IGNORECASE"],
                                message=(
                                    "Ingresa un dominio o host válido sin esquema ni puerto "
                                    "(ejemplo: crm.ejemplo.org o localhost)."
                                ),
                                regex=(
                                    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                                    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
                                ),
                            )
                        ],
                        verbose_name="Dominio",
                    ),
                ),
                ("es_principal", models.BooleanField(default=False, verbose_name="Es principal")),
                ("creado_en", models.DateTimeField(blank=True, editable=False)),
                ("actualizado_en", models.DateTimeField(blank=True, editable=False)),
                ("history_id", models.AutoField(primary_key=True, serialize=False)),
                ("history_date", models.DateTimeField(db_index=True)),
                ("history_change_reason", models.CharField(max_length=100, null=True)),
                (
                    "history_type",
                    models.CharField(
                        choices=[("+", "Created"), ("~", "Changed"), ("-", "Deleted")],
                        max_length=1,
                    ),
                ),
            ],
            options={
                "verbose_name": "historical Dominio de Organización",
                "verbose_name_plural": "historical Dominios de Organización",
                "ordering": ("-history_date", "-history_id"),
                "get_latest_by": ("history_date", "history_id"),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.CreateModel(
            name="OrganizationDomain",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "dominio",
                    models.CharField(
                        db_index=True,
                        max_length=255,
                        unique=True,
                        validators=[
                            django.core.validators.RegexValidator(
                                flags=re.RegexFlag["IGNORECASE"],
                                message=(
                                    "Ingresa un dominio o host válido sin esquema ni puerto "
                                    "(ejemplo: crm.ejemplo.org o localhost)."
                                ),
                                regex=(
                                    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                                    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
                                ),
                            )
                        ],
                        verbose_name="Dominio",
                    ),
                ),
                ("es_principal", models.BooleanField(default=False, verbose_name="Es principal")),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Dominio de Organización",
                "verbose_name_plural": "Dominios de Organización",
                "ordering": ["-es_principal", "dominio"],
            },
        ),
        migrations.AddField(
            model_name="historicalorganization",
            name="estado",
            field=models.CharField(
                choices=[("activa", "Activa"), ("suspendida", "Suspendida")],
                db_index=True,
                default="activa",
                max_length=20,
                verbose_name="Estado",
            ),
        ),
        migrations.AddField(
            model_name="historicalorganization",
            name="slug",
            field=models.SlugField(blank=True, default="", max_length=80, verbose_name="Slug"),
        ),
        migrations.AddField(
            model_name="organization",
            name="estado",
            field=models.CharField(
                choices=[("activa", "Activa"), ("suspendida", "Suspendida")],
                db_index=True,
                default="activa",
                max_length=20,
                verbose_name="Estado",
            ),
        ),
        migrations.AddField(
            model_name="organization",
            name="slug",
            field=models.SlugField(blank=True, default="", max_length=80, verbose_name="Slug"),
        ),
        migrations.AddField(
            model_name="historicalorganizationdomain",
            name="history_user",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="historicalorganizationdomain",
            name="organizacion",
            field=models.ForeignKey(
                blank=True,
                db_constraint=False,
                null=True,
                on_delete=django.db.models.deletion.DO_NOTHING,
                related_name="+",
                to="core.organization",
            ),
        ),
        migrations.AddField(
            model_name="organizationdomain",
            name="organizacion",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="dominios",
                to="core.organization",
            ),
        ),
        migrations.AddConstraint(
            model_name="organizationdomain",
            constraint=models.CheckConstraint(
                condition=models.Q(("dominio", ""), _negated=True),
                name="org_domain_dominio_no_vacio",
            ),
        ),
        migrations.AddConstraint(
            model_name="organizationdomain",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("dominio"),
                name="uniq_org_domain_dominio_lower",
            ),
        ),
        migrations.AddConstraint(
            model_name="organizationdomain",
            constraint=models.UniqueConstraint(
                condition=models.Q(("es_principal", True)),
                fields=("organizacion",),
                name="uniq_org_domain_principal_por_org",
            ),
        ),
    ]
