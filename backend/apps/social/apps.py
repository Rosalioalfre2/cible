from django.apps import AppConfig


class SocialConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.social"
    verbose_name = "Redes Sociales: Comentarios y Calendario"

    def ready(self):
        from apps.channels.signals import meta_webhook_recibido
        from apps.social import services

        meta_webhook_recibido.connect(
            services.on_meta_webhook, dispatch_uid="social.on_meta_webhook"
        )
