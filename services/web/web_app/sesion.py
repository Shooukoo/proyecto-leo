"""Sesión del usuario, control de acceso por rol y navegación."""

from functools import wraps

from django.shortcuts import redirect, render

from .api import Api

GESTION = ("operador", "gerente", "admin_sistema")

INICIO = {
    "cliente": "cliente_pedidos",
    "repartidor": "repartidor_ruta",
    "operador": "operador_pedidos",
    "gerente": "gerente_indicadores",
    "admin_sistema": "admin_usuarios",
}

NAVEGACION = {
    "cliente": [
        ("cliente_pedidos", "Pedidos"),
        ("cliente_nuevo", "Nuevo"),
        ("cliente_chat", "Chat"),
        ("cliente_avisos", "Avisos"),
    ],
    "repartidor": [
        ("repartidor_ruta", "Pedidos"),
        ("repartidor_entrega_actual", "Entrega"),
        ("repartidor_incidencia_actual", "Incidencia"),
    ],
    "operador": [
        ("operador_pedidos", "Pedidos"),
        ("operador_pedido_nuevo", "Nuevo pedido"),
        ("operador_clientes", "Clientes"),
        ("operador_flota", "Flota"),
        ("operador_chats", "Conversaciones"),
    ],
    "gerente": [("gerente_indicadores", "Indicadores"), ("gerente_reportes", "Reportes")],
    "admin_sistema": [("admin_usuarios", "Usuarios y roles"), ("admin_servicios", "Servicios")],
}

NOMBRE_ROL = {
    "cliente": "Cliente",
    "repartidor": "Repartidor",
    "operador": "Operador",
    "gerente": "Gerente",
    "admin_sistema": "Administrador",
}


def abrir(request, datos_login):
    request.session.flush()
    request.session["access"] = datos_login["access"]
    request.session["refresh"] = datos_login["refresh"]
    request.session["usuario"] = datos_login["user"]


def requiere_rol(*roles):
    """Filtra pantallas por rol; la autorización real la imponen las APIs."""

    def decorar(vista):
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            usuario = request.session.get("usuario")
            if not usuario:
                return redirect("entrar")
            if usuario["rol"] not in roles:
                return render(request, "error.html", {"mensaje": "No tienes acceso."}, status=403)
            request.usuario = usuario
            request.api = Api(request)
            return vista(request, *args, **kwargs)

        return envuelta

    return decorar


def contexto(request):
    usuario = getattr(request, "session", {}).get("usuario")
    if not usuario:
        return {}
    rol = usuario["rol"]
    return {
        "usuario": usuario,
        "nombre_rol": NOMBRE_ROL.get(rol, rol),
        "navegacion": NAVEGACION.get(rol, []),
    }
