import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render

from ..api import ApiError
from ..formularios import ROLES, UsuarioForm, aplicar_errores
from ..sesion import requiere_rol
from .comun import pagina

solo_admin = requiere_rol("admin_sistema")

SERVICIOS = [
    ("auth", 8001, "PostgreSQL"),
    ("pedidos", 8002, "PostgreSQL"),
    ("tracking", 8003, "MongoDB"),
    ("chatbot", 8004, "MongoDB"),
]
PLANEADOS = ["API Gateway", "Redis pub/sub", "Rutas (OR-Tools)", "Reparto", "Notificaciones"]


@solo_admin
def usuarios(request):
    claves = ("search", "rol", "is_active", "page")
    filtros = {k: request.GET[k] for k in claves if request.GET.get(k)}
    datos = request.api.get("auth", "/api/users/", **filtros)
    return render(
        request, "admin/usuarios.html", {"pagina": pagina(request, datos), "roles": ROLES}
    )


@solo_admin
def usuario_form(request, pk=None):
    api = request.api
    actual = api.get("auth", f"/api/users/{pk}/") if pk else None
    form = UsuarioForm(request.POST or None, initial=actual)
    if form.is_valid():
        datos = dict(form.cleaned_data)
        if not datos["password"]:
            datos.pop("password")
        try:
            if actual:
                api.patch("auth", f"/api/users/{pk}/", datos)
            else:
                api.post("auth", "/api/users/", datos)
            messages.success(request, "Usuario guardado.")
            return redirect("admin_usuarios")
        except ApiError as e:
            aplicar_errores(form, e)
    return render(request, "admin/usuario_form.html", {"form": form, "actual": actual})


def _salud(nombre):
    base = getattr(settings, f"{nombre.upper()}_URL")
    try:
        return requests.get(f"{base}/health/", timeout=2).ok
    except requests.RequestException:
        return False


@solo_admin
def servicios(request):
    estado = [{"nombre": n, "puerto": p, "datos": d, "activo": _salud(n)} for n, p, d in SERVICIOS]
    return render(request, "admin/servicios.html", {"servicios": estado, "planeados": PLANEADOS})
