from rest_framework import serializers

from apps.campaigns.models import (
    TEXTO_CSAT,
    TEXTO_NPS,
    Campaign,
    CampaignSettings,
    CsatResponse,
    CsatSettings,
    Sequence,
    SequenceStep,
    Template,
    TipoEncuesta,
    ZonaHorariaRegla,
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
            "id", "nombre", "canal", "plantilla", "mensaje", "etiquetas", "etiquetas_excluir",
            "plantilla_b", "porcentaje_b", "hora_envio_local", "estado", "programada_en", "iniciada_en", "finalizada_en", "creado_en", "resumen",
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
        for campo in ("etiquetas", "etiquetas_excluir"):
            if any(t.organizacion_id != org.id for t in attrs.get(campo, [])):
                raise serializers.ValidationError({campo: "Etiqueta inválida."})
        if {t.id for t in attrs.get("etiquetas", [])} & {t.id for t in attrs.get("etiquetas_excluir", [])}:
            raise serializers.ValidationError(
                {"etiquetas_excluir": "Una etiqueta no puede incluirse y excluirse a la vez."}
            )
        plantilla_b = attrs.get("plantilla_b") or getattr(self.instance, "plantilla_b", None)
        if plantilla_b:
            if plantilla_b.organizacion_id != org.id:
                raise serializers.ValidationError({"plantilla_b": "Plantilla inválida."})
            if not plantilla:
                raise serializers.ValidationError({"plantilla_b": "El A/B requiere la plantilla A."})
        if not 0 <= attrs.get("porcentaje_b", 50) <= 100:
            raise serializers.ValidationError({"porcentaje_b": "Debe estar entre 0 y 100."})
        return attrs


class AudienciaEntradaSerializer(serializers.Serializer):
    etiquetas = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    etiquetas_excluir = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)


class AudienciaSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    enviables = serializers.IntegerField()
    omitidos = serializers.IntegerField()


class MetricasGrupoSerializer(serializers.Serializer):
    enviados = serializers.IntegerField()
    entregados = serializers.IntegerField()
    leidos = serializers.IntegerField()
    fallidos = serializers.IntegerField()
    respondidos = serializers.IntegerField()


class MetricasCampanaSerializer(serializers.Serializer):
    total = MetricasGrupoSerializer()
    por_variante = serializers.DictField(child=MetricasGrupoSerializer())


class ZonaHorariaReglaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZonaHorariaRegla
        fields = ["id", "pais", "zona_horaria"]

    def validate_zona_horaria(self, v):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Zona horaria no válida (ej. America/Mexico_City).") from None
        return v

    def validate_pais(self, v):
        v = v.strip()
        org = self.context["request"].user.organizacion
        dup = ZonaHorariaRegla.objects.filter(organizacion=org, pais__iexact=v)
        if self.instance:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise serializers.ValidationError("Ya existe una regla para este país.")
        return v


class TendenciaPuntoSerializer(serializers.Serializer):
    respuestas = serializers.IntegerField()
    valor = serializers.FloatField(allow_null=True)


class TendenciaPeriodoSerializer(TendenciaPuntoSerializer):
    periodo = serializers.DateField()


class TendenciaAsesorSerializer(TendenciaPuntoSerializer):
    asesor = serializers.CharField(allow_null=True)
    serie = TendenciaPeriodoSerializer(many=True)


class TendenciaEncuestasSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=TipoEncuesta.choices)
    agrupar = serializers.CharField()
    general = TendenciaPuntoSerializer()
    por_periodo = TendenciaPeriodoSerializer(many=True)
    por_asesor = TendenciaAsesorSerializer(many=True)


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
        fields = ["activa", "tipo", "texto", "plantilla", "horas_vigencia"]

    def validate_plantilla(self, p):
        if p and p.organizacion_id != self.context["request"].user.organizacion_id:
            raise serializers.ValidationError("Plantilla inválida.")
        return p

    def validate_horas_vigencia(self, v):
        if not 1 <= v <= 720:
            raise serializers.ValidationError("La vigencia va de 1 a 720 horas.")
        return v

    def validate(self, data):
        # Al cambiar el tipo sin tocar el texto predeterminado, se usa el predeterminado del nuevo tipo.
        if self.instance and "tipo" in data and "texto" not in data and data["tipo"] != self.instance.tipo:
            if self.instance.texto in (TEXTO_CSAT, TEXTO_NPS):
                data["texto"] = TEXTO_NPS if data["tipo"] == TipoEncuesta.NPS else TEXTO_CSAT
        if data.get("activa") and not (data.get("texto", self.instance and self.instance.texto) or "").strip():
            raise serializers.ValidationError({"texto": "El texto de la encuesta es obligatorio."})
        return data
