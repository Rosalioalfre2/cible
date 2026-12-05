from drf_spectacular.utils import extend_schema
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import HasPermissionCode
from apps.core.viewsets import OrgScopedAPIView
from apps.importacion.serializers import ImportarDatosSerializer
from apps.importacion.services import importar_datos


class ImportarDatosView(OrgScopedAPIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "importacion:datos:importar"
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = ImportarDatosSerializer

    @extend_schema(request=ImportarDatosSerializer, responses={200: dict})
    def post(self, request):
        s = ImportarDatosSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return Response(
            importar_datos(
                organizacion=self.get_organizacion(),
                usuario=request.user,
                contactos=d.get("contactos"),
                embudos=d.get("embudos"),
                reglas=d.get("reglas"),
                dry_run=d["dry_run"],
                request=request,
            )
        )
