import json
import os
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsPlatformAdmin, require_permission


class BackupItemSerializer(serializers.Serializer):
    id = serializers.CharField()
    timestamp = serializers.DateTimeField()
    status = serializers.CharField()
    database = serializers.CharField()
    pg_version = serializers.CharField()
    db_file = serializers.CharField()
    db_size_bytes = serializers.IntegerField()
    db_sha256 = serializers.CharField()
    media_file = serializers.CharField(allow_blank=True)
    media_size_bytes = serializers.IntegerField()
    media_sha256 = serializers.CharField(allow_blank=True)
    tiene_manifest = serializers.BooleanField()


class BackupStatusResponseSerializer(serializers.Serializer):
    directorio_configurado = serializers.CharField()
    directorio_existe = serializers.BooleanField()
    retencion_dias = serializers.IntegerField()
    total_respaldos = serializers.IntegerField()
    tamano_total_bytes = serializers.IntegerField()
    ultimo_respaldo = serializers.DateTimeField(allow_null=True)
    respaldos = BackupItemSerializer(many=True)


def _safe_file_size(base_dir: Path, filename: str) -> int:
    if not filename:
        return 0
    clean_name = os.path.basename(filename)
    candidate = (base_dir / clean_name).resolve()
    if candidate.parent != base_dir.resolve() or not candidate.is_file():
        return 0
    return candidate.stat().st_size


def _list_backups_from_dir(backup_dir: Path, limit: int = 50) -> dict:
    retention_days = int(getattr(settings, "BACKUP_RETENTION_DAYS", 14))
    if not backup_dir.exists() or not backup_dir.is_dir():
        return {
            "directorio_configurado": str(backup_dir),
            "directorio_existe": False,
            "retencion_dias": retention_days,
            "total_respaldos": 0,
            "tamano_total_bytes": 0,
            "ultimo_respaldo": None,
            "respaldos": [],
        }

    resolved_base = backup_dir.resolve()
    items: list[dict] = []
    seen_db_files: set[str] = set()

    # 1. Leer manifiestos generados por infra/backup/backup.sh
    manifest_files = sorted(
        resolved_base.glob("manifest_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for mf in manifest_files:
        try:
            raw = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        db_file = os.path.basename(str(raw.get("db_file") or ""))
        media_file = os.path.basename(str(raw.get("media_file") or ""))
        db_size = _safe_file_size(resolved_base, db_file) or int(raw.get("db_size_bytes") or 0)
        media_size = _safe_file_size(resolved_base, media_file) or int(
            raw.get("media_size_bytes") or 0
        )
        ts = raw.get("timestamp") or datetime.fromtimestamp(mf.stat().st_mtime, tz=UTC).isoformat()
        if db_file:
            seen_db_files.add(db_file)
        items.append(
            {
                "id": str(raw.get("id") or mf.stem.replace("manifest_", "")),
                "timestamp": ts,
                "status": str(raw.get("status") or ("ok" if db_size > 0 else "incompleto")),
                "database": str(raw.get("database") or ""),
                "pg_version": str(raw.get("pg_version") or ""),
                "db_file": db_file,
                "db_size_bytes": db_size,
                "db_sha256": str(raw.get("db_sha256") or ""),
                "media_file": media_file,
                "media_size_bytes": media_size,
                "media_sha256": str(raw.get("media_sha256") or ""),
                "tiene_manifest": True,
            }
        )

    # 2. Incluir volcados sueltos (.dump / .sql.gz) que no tengan manifiesto
    standalone_patterns = ("db_*.dump", "*.dump", "*.sql.gz")
    standalone_files: list[Path] = []
    for pattern in standalone_patterns:
        standalone_files.extend(resolved_base.glob(pattern))
    standalone_files = sorted(
        {p.resolve() for p in standalone_files if p.is_file()},
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for df in standalone_files:
        if df.name in seen_db_files:
            continue
        seen_db_files.add(df.name)
        st = df.stat()
        ts = datetime.fromtimestamp(st.st_mtime, tz=UTC).isoformat()
        items.append(
            {
                "id": df.stem,
                "timestamp": ts,
                "status": "ok" if st.st_size > 0 else "incompleto",
                "database": "",
                "pg_version": "",
                "db_file": df.name,
                "db_size_bytes": st.st_size,
                "db_sha256": "",
                "media_file": "",
                "media_size_bytes": 0,
                "media_sha256": "",
                "tiene_manifest": False,
            }
        )

    items.sort(key=lambda x: str(x["timestamp"]), reverse=True)
    limited = items[:limit]
    total_bytes = sum(i["db_size_bytes"] + i["media_size_bytes"] for i in items)
    ultimo = limited[0]["timestamp"] if limited else None

    return {
        "directorio_configurado": str(backup_dir),
        "directorio_existe": True,
        "retencion_dias": retention_days,
        "total_respaldos": len(items),
        "tamano_total_bytes": total_bytes,
        "ultimo_respaldo": ultimo,
        "respaldos": limited,
    }


class BackupStatusView(APIView):
    """Endpoint de solo lectura que lista los últimos respaldos desde BACKUP_DIR."""

    permission_classes = [IsAuthenticated, IsPlatformAdmin, require_permission("core:respaldo:ver")]

    @extend_schema(responses=BackupStatusResponseSerializer, tags=["Respaldos"])
    def get(self, request):
        backup_dir = Path(getattr(settings, "BACKUP_DIR", settings.BASE_DIR / "backups"))
        payload = _list_backups_from_dir(backup_dir)
        serializer = BackupStatusResponseSerializer(payload)
        return Response(serializer.data)
