from drf_spectacular.utils import extend_schema
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasPermissionCode
from apps.migracion.serializers import ImportarAumenta2Serializer
from apps.migracion.services import importar_aumenta2


class ImportarAumenta2View(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "migracion:aumenta2:importar"
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = ImportarAumenta2Serializer

    @extend_schema(request=ImportarAumenta2Serializer, responses={200: dict})
    def post(self, request):
        s = ImportarAumenta2Serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return Response(
            importar_aumenta2(
                organizacion=request.user.organizacion,
                usuario=request.user,
                contactos=d.get("contactos"),
                embudos=d.get("embudos"),
                reglas=d.get("reglas"),
                dry_run=d["dry_run"],
                request=request,
            )
        )
