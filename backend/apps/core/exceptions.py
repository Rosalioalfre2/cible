from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return response

    data = response.data
    if isinstance(data, dict) and "detail" in data and len(data) == 1:
        response.data = {
            "detail": str(data["detail"]),
            "errors": {},
        }
    elif isinstance(data, dict):
        detail = data.pop("detail", None)
        response.data = {
            "detail": str(detail) if detail else "Revisa los campos del formulario.",
            "errors": data,
        }
    elif isinstance(data, list):
        response.data = {
            "detail": str(data[0]) if data else "Error en la solicitud.",
            "errors": {"non_field_errors": data},
        }
    return response
