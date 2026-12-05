from django.contrib import messages
from django.shortcuts import redirect, render

from .api import ApiError, SesionExpirada


class ErroresApiMiddleware:
    """Convierte los fallos de las APIs que una vista no maneja en páginas legibles."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, error):
        if isinstance(error, SesionExpirada):
            request.session.flush()
            messages.error(request, "Tu sesión expiró. Inicia sesión de nuevo.")
            return redirect("entrar")
        if isinstance(error, ApiError):
            # 424 y no 5xx: Django no guarda la sesión en un 5xx y se perdería el refresh rotado.
            estado = error.status if error.status in (400, 403, 404, 429) else 424
            return render(request, "error.html", {"mensaje": str(error)}, status=estado)
        return None
