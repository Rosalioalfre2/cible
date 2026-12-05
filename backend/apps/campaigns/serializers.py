from rest_framework import serializers

from apps.campaigns.models import (
    Campaign,
    CampaignSettings,
    CsatResponse,
    CsatSettings,
    Sequence,
    SequenceStep,
    Template,
)


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Template
        fields = ["id", "canal", "nombre", "idioma", "categoria", "estado", "cuerpo", "sincronizada_en"]
        read_only_fields = fields


class CampaignSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CampaignSettings
        fields = ["mensajes_por_minuto", "max_reintentos", "reintento_minutos"]


class CampaignSerializer(serializers.ModelSerializer):
    resumen = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = [
            "id", "nombre", "canal", "plantilla", "mensaje", "etiquetas", "estado",
            "programada_en", "iniciada_en", "finalizada_en", "creado_en", "resumen",
        ]
        read_only_fields = ["estado", "iniciada_en", "finalizada_en", "creado_en"]

    def get_resumen(self, obj) -> dict:
        from apps.campaigns.services import resumen_campana

        return resumen_campana(obj)

    def validate(self, attrs):
        org = self.context["request"].user.organizacion
        canal = attrs.get("canal") or getattr(self.instance, "canal", None)
        plantilla = attrs.get("plantilla") or getattr(self.instance, "plantilla", None)
        mensaje = attrs.get("mensaje", getattr(self.instance, "mensaje", ""))
        if canal and canal.organizacion_id != org.id:
            raise serializers.ValidationError({"canal": "Canal inválido."})
        if plantilla and plantilla.organizacion_id != org.id:
            raise serializers.ValidationError({"plantilla": "Plantilla inválida."})
        if not plantilla and not mensaje:
            raise serializers.ValidationError("Indica una plantilla o un mensaje.")
        if any(t.organizacion_id != org.id for t in attrs.get("etiquetas", [])):
            raise serializers.ValidationError({"etiquetas": "Etiqueta inválida."})
        return attrs


class SequenceStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = SequenceStep
        fields = ["orden", "espera_horas", "plantilla", "mensaje"]

    def validate_plantilla(self, plantilla):
        request = self.context.get("request")
        if plantilla and request and request.user.organizacion_id:
            if plantilla.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("Plantilla inválida.")
        return plantilla


class SequenceSerializer(serializers.ModelSerializer):
    pasos = SequenceStepSerializer(many=True)

    class Meta:
        model = Sequence
        fields = ["id", "nombre", "canal", "activa", "pasos"]

    def validate_canal(self, canal):
        if canal.organizacion_id != self.context["request"].user.organizacion_id:
            raise serializers.ValidationError("Canal inválido.")
        return canal

    def validate(self, attrs):
        org_id = self.context["request"].user.organizacion_id
        for paso in attrs.get("pasos", []):
            plantilla = paso.get("plantilla")
            if plantilla and plantilla.organizacion_id != org_id:
                raise serializers.ValidationError(
                    {"pasos": "Una de las plantillas no pertenece a tu organización."}
                )
        return attrs

    def create(self, validated):
        pasos = validated.pop("pasos")
        seq = Sequence.objects.create(**validated)
        SequenceStep.objects.bulk_create(SequenceStep(secuencia=seq, **p) for p in pasos)
        return seq

    def update(self, instance, validated):
        pasos = validated.pop("pasos", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        if pasos is not None:
            instance.pasos.all().delete()
            SequenceStep.objects.bulk_create(SequenceStep(secuencia=instance, **p) for p in pasos)
        return instance


class CsatSerializer(serializers.ModelSerializer):
    class Meta:
        model = CsatResponse
        fields = ["id", "conversacion", "puntaje", "comentario", "creado_en"]
        read_only_fields = ["creado_en"]

    def validate_puntaje(self, v):
        if not 1 <= v <= 5:
            raise serializers.ValidationError("El puntaje va de 1 a 5.")
        return v

    def validate_conversacion(self, conv):
        if conv.organizacion_id != self.context["request"].user.organizacion_id:
            raise serializers.ValidationError("Conversación inválida.")
        return conv


class ReporteSLADepartamentoSerializer(serializers.Serializer):
    nombre_departamento = serializers.CharField(allow_null=True)
    total = serializers.IntegerField()
    incumplidas = serializers.IntegerField()


class ReporteSLASerializer(serializers.Serializer):
    total = serializers.IntegerField()
    incumplidas = serializers.IntegerField()
    cumplimiento_pct = serializers.FloatField(allow_null=True)
    por_departamento = ReporteSLADepartamentoSerializer(many=True)


class ReporteTiemposAsesorSerializer(serializers.Serializer):
    asesor = serializers.CharField(allow_null=True)
    conversaciones = serializers.IntegerField()
    primera_respuesta_promedio_seg = serializers.FloatField(allow_null=True)


class ReporteTiemposSerializer(serializers.Serializer):
    respondidas = serializers.IntegerField()
    primera_respuesta_promedio_seg = serializers.FloatField(allow_null=True)
    por_asesor = ReporteTiemposAsesorSerializer(many=True)


class ReporteCsatSerializer(serializers.Serializer):
    respuestas = serializers.IntegerField()
    promedio = serializers.FloatField(allow_null=True)
    distribucion = serializers.DictField(child=serializers.IntegerField())


class CsatSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CsatSettings
        fields = ["activa", "texto", "plantilla", "horas_vigencia"]

    def validate_plantilla(self, p):
        if p and p.organizacion_id != self.context["request"].user.organizacion_id:
            raise serializers.ValidationError("Plantilla inválida.")
        return p

    def validate_horas_vigencia(self, v):
        if not 1 <= v <= 720:
            raise serializers.ValidationError("La vigencia va de 1 a 720 horas.")
        return v

    def validate(self, data):
        if data.get("activa") and not (data.get("texto", self.instance and self.instance.texto) or "").strip():
            raise serializers.ValidationError({"texto": "El texto de la encuesta es obligatorio."})
        return data
