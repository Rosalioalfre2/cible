from rest_framework import serializers


class ImportarAumenta2Serializer(serializers.Serializer):
    contactos = serializers.FileField(required=False)
    embudos = serializers.FileField(required=False)
    reglas = serializers.FileField(required=False)
    dry_run = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if not any(attrs.get(k) for k in ("contactos", "embudos", "reglas")):
            raise serializers.ValidationError("Sube al menos un archivo (contactos, embudos o reglas).")
        return attrs
