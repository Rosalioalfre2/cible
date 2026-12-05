from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.inbox.models import Conversation

from . import csat


@receiver(post_save, sender=Conversation)
def encuesta_al_cerrar(sender, instance, created, update_fields, **kwargs):
    if instance.estado in csat.CERRADAS and (update_fields is None or "estado" in update_fields):
        csat.enviar_encuesta(instance)
