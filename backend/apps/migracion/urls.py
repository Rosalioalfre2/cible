from django.urls import path

from apps.migracion.views import ImportarAumenta2View

urlpatterns = [path("aumenta2/", ImportarAumenta2View.as_view(), name="migracion-aumenta2")]
