"""Campo de embeddings: columna pgvector en PostgreSQL; texto JSON solo en SQLite (tests locales)."""

import json

from django.conf import settings
from pgvector.django import VectorExtension, VectorField


class EmbeddingField(VectorField):
    def db_type(self, connection):
        return super().db_type(connection) if connection.vendor == "postgresql" else "text"

    def get_db_prep_value(self, value, connection, prepared=False):
        if connection.vendor == "postgresql":
            return super().get_db_prep_value(value, connection, prepared)
        return None if value is None else json.dumps([float(x) for x in value])

    def from_db_value(self, value, expression, connection):
        if connection.vendor == "postgresql":
            return super().from_db_value(value, expression, connection)
        return None if value is None else json.loads(value)

    def to_python(self, value):
        return json.loads(value) if isinstance(value, str) else value


class VectorExtensionPostgres(VectorExtension):
    """CREATE EXTENSION vector, omitida en SQLite."""

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        pass


def dimensiones() -> int:
    return settings.AI_EMBEDDING_DIMS
