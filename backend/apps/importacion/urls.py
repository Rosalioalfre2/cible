from django.urls import path

from apps.importacion.views import ImportarDatosView

urlpatterns = [path("datos/", ImportarDatosView.as_view(), name="importacion-datos")]
