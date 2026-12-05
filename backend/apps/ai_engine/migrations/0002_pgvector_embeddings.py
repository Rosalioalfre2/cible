import apps.ai_engine.fields
from django.db import migrations


def reiniciar_indice(apps, schema_editor):
    # Los embeddings JSON anteriores no sirven como vectores: los documentos se reindexan.
    apps.get_model("ai_engine", "KnowledgeChunk").objects.all().delete()
    apps.get_model("ai_engine", "KnowledgeDocument").objects.filter(estado="indexado").update(
        estado="pendiente"
    )


def crear_hnsw(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(
            "CREATE INDEX IF NOT EXISTS ai_chunk_embedding_hnsw ON ai_engine_knowledgechunk "
            "USING hnsw (embedding vector_cosine_ops)"
        )


def borrar_hnsw(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP INDEX IF EXISTS ai_chunk_embedding_hnsw")


class Migration(migrations.Migration):

    dependencies = [
        ("ai_engine", "0001_initial"),
    ]

    operations = [
        apps.ai_engine.fields.VectorExtensionPostgres(),
        migrations.RunPython(reiniciar_indice, migrations.RunPython.noop),
        migrations.RemoveField(model_name="knowledgechunk", name="embedding"),
        migrations.AddField(
            model_name="knowledgechunk",
            name="embedding",
            field=apps.ai_engine.fields.EmbeddingField(blank=True, dimensions=1536, null=True),
        ),
        migrations.RunPython(crear_hnsw, borrar_hnsw),
    ]
