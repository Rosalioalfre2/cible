from django.dispatch import Signal

# Se emite tras validar la firma HMAC de un webhook Meta. Args: channel, payload.
meta_webhook_recibido = Signal()
