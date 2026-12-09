"""Sesión del usuario, control de acceso por rol y navegación."""

from functools import wraps

from django.shortcuts import redirect, render

from .api import Api

GESTION = ("operador", "gerente", "admin_sistema")

INICIO = {
    "cliente": "cliente_pedidos",
    "repartidor": "repartidor_ruta",
    "operador": "operador_resumen",
    "gerente": "gerente_indicadores",
    "admin_sistema": "admin_usuarios",
}

# Cada sección: (ruta, texto, icono, otras rutas que la marcan como activa).
_PEDIDOS = (
    "operador_pedidos",
    "Pedidos",
    "pedidos",
    ("operador_pedido", "operador_pedido_nuevo", "operador_pedido_editar"),
)
_POR_ASIGNAR = ("operador_por_asignar", "Por asignar", "bandeja", ())
_FLOTA = ("operador_flota", "Flota", "camion", ())
_CLIENTES = (
    "operador_clientes",
    "Clientes",
    "personas",
    (
        "operador_cliente",
        "operador_cliente_nuevo",
        "operador_cliente_editar",
        "operador_direccion_nueva",
        "operador_direccion_editar",
    ),
)
_CONVERSACIONES = ("operador_chats", "Conversaciones", "chat", ())
_INDICADORES = ("gerente_indicadores", "Indicadores", "grafica", ())
_REPORTES = ("gerente_reportes", "Reportes", "documento", ())

# Grupos de la barra lateral (panel). En móvil se usan las secciones sin agrupar.
NAVEGACION = {
    "cliente": [
        (
            "",
            [
                ("cliente_pedidos", "Envíos", "paquete", ("cliente_pedido", "cliente_nuevo")),
                (
                    "cliente_direcciones",
                    "Direcciones",
                    "pin",
                    ("cliente_direccion_nueva",),
                ),
                ("cliente_chat", "Asistente", "chat", ()),
                ("cliente_avisos", "Avisos", "campana", ()),
                ("cuenta", "Cuenta", "usuario", ()),
            ],
        )
    ],
    "repartidor": [
        (
            "",
            [
                (
                    "repartidor_ruta",
                    "Ruta",
                    "ruta",
                    ("repartidor_pedido", "repartidor_evidencia", "repartidor_incidencia"),
                ),
                ("repartidor_historial", "Historial", "reloj", ()),
                ("cuenta", "Cuenta", "usuario", ()),
            ],
        )
    ],
    "operador": [
        (
            "Operación",
            [("operador_resumen", "Resumen", "resumen", ()), _PEDIDOS, _POR_ASIGNAR, _FLOTA],
        ),
        ("Clientes", [_CLIENTES]),
        ("Atención", [_CONVERSACIONES]),
    ],
    "gerente": [
        ("Análisis", [_INDICADORES, _REPORTES]),
        ("Operación", [_PEDIDOS, _FLOTA]),
        ("Clientes", [_CLIENTES]),
    ],
    "admin_sistema": [
        (
            "Sistema",
            [
                (
                    "admin_usuarios",
                    "Usuarios y roles",
                    "escudo",
                    ("admin_usuario", "admin_usuario_nuevo"),
                ),
                ("admin_servicios", "Servicios", "servidor", ()),
            ],
        ),
    ],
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


def navegacion(rol, actual):
    """Grupos de secciones del rol, con la sección de la pantalla actual marcada."""
    return [
        {
            "titulo": titulo,
            "secciones": [
                {"ruta": ruta, "texto": texto, "icono": icono, "activa": actual in (ruta, *otras)}
                for ruta, texto, icono, otras in secciones
            ],
        }
        for titulo, secciones in NAVEGACION.get(rol, [])
    ]


def contexto(request):
    usuario = getattr(request, "session", {}).get("usuario")
    if not usuario:
        return {}
    rol = usuario["rol"]
    coincidencia = getattr(request, "resolver_match", None)
    grupos = navegacion(rol, coincidencia.url_name if coincidencia else None)
    return {
        "usuario": usuario,
        "nombre_rol": NOMBRE_ROL.get(rol, rol),
        "navegacion": grupos,
        "secciones": [s for g in grupos for s in g["secciones"]],
    }
