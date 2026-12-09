from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .. import sesion
from ..api import Api, ApiError, SesionExpirada
from ..formularios import LoginForm, RegistroForm, aplicar_errores
from ..sesion import NOMBRE_ROL, requiere_rol


def inicio(request):
    usuario = request.session.get("usuario")
    return redirect(sesion.INICIO.get(usuario["rol"], "entrar") if usuario else "entrar")


def _iniciar(request, email, password):
    datos = Api(request).post(
        "auth", "/api/auth/login/", {"email": email, "password": password}, auth=False
    )
    sesion.abrir(request, datos)


def entrar(request):
    form = LoginForm(request.POST or None)
    if form.is_valid():
        try:
            _iniciar(request, **form.cleaned_data)
            return redirect("inicio")
        except ApiError as e:
            if e.status == 401:
                form.add_error(None, "Correo o contraseña incorrectos.")
            else:
                aplicar_errores(form, e)
    return render(request, "acceso/entrar.html", {"form": form})


def registro(request):
    form = RegistroForm(request.POST or None)
    if form.is_valid():
        datos = form.cleaned_data
        api = Api(request)
        try:
            api.post("auth", "/api/auth/register/", datos, auth=False)
            _iniciar(request, datos["email"], datos["password"])
        except ApiError as e:
            aplicar_errores(form, e)
        else:
            nombre = f"{datos['first_name']} {datos['last_name']}".strip()
            try:
                api.post(
                    "pedidos",
                    "/api/clientes/me/",
                    {"nombre": nombre, "telefono": datos["telefono"]},
                )
            except ApiError:
                # La cuenta ya existe; la pantalla "sin vincular" permite crear la ficha después.
                messages.error(request, "Tu cuenta se creó, pero falta completar tu ficha.")
            return redirect("inicio")
    return render(request, "acceso/registro.html", {"form": form})


@require_POST
def salir(request):
    api = Api(request)
    for _ in range(2):
        refresh = request.session.get("refresh")
        if not refresh:
            break
        try:
            api.post("auth", "/api/auth/logout/", {"refresh": refresh})
            break
        except SesionExpirada:
            break
        except ApiError:
            # Si el access estaba vencido, el refresh rotó a media llamada: se invalida el nuevo.
            if request.session.get("refresh") == refresh:
                break
    request.session.flush()
    return redirect("entrar")


@requiere_rol(*NOMBRE_ROL)
def cuenta(request):
    ficha = None
    if request.usuario["rol"] == "cliente":
        ficha = request.api.opcional("pedidos", "/api/clientes/me/")
    movil = request.usuario["rol"] in ("cliente", "repartidor")
    return render(
        request,
        "cuenta.html",
        {"ficha": ficha, "base": "base_movil.html" if movil else "base_panel.html"},
    )
