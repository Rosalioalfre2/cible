from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.contacts.views import (
    AlliedOrganizationViewSet,
    ContactTagViewSet,
    ContactViewSet,
    CustomFieldDefinitionViewSet,
    HabeasDataRequestViewSet,
)

router = DefaultRouter()
router.register("contactos", ContactViewSet, basename="contactos")
router.register("organizaciones-aliadas", AlliedOrganizationViewSet, basename="organizaciones-aliadas")
router.register("etiquetas", ContactTagViewSet, basename="etiquetas-contacto")
router.register("campos-dinamicos", CustomFieldDefinitionViewSet, basename="campos-dinamicos")
router.register("solicitudes-habeas-data", HabeasDataRequestViewSet, basename="solicitudes-habeas-data")

urlpatterns = [
    path("", include(router.urls)),
]
