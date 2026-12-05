from django.urls import path

from .views import acceso, administrador, cliente, gerente, operador, repartidor

urlpatterns = [
    path("", acceso.inicio, name="inicio"),
    path("entrar/", acceso.entrar, name="entrar"),
    path("registro/", acceso.registro, name="registro"),
    path("salir/", acceso.salir, name="salir"),
    path("cliente/", cliente.pedidos, name="cliente_pedidos"),
    path("cliente/ficha/", cliente.ficha, name="cliente_ficha"),
    path("cliente/pedidos/<int:pk>/", cliente.pedido, name="cliente_pedido"),
    path("cliente/nuevo/", cliente.nuevo, name="cliente_nuevo"),
    path("cliente/chat/", cliente.chat, name="cliente_chat"),
    path("cliente/avisos/", cliente.avisos, name="cliente_avisos"),
    path("repartidor/", repartidor.ruta, name="repartidor_ruta"),
    path("repartidor/entrega/", repartidor.entrega_actual, name="repartidor_entrega_actual"),
    path(
        "repartidor/incidencia/",
        repartidor.incidencia_actual,
        name="repartidor_incidencia_actual",
    ),
    path("repartidor/pedidos/<int:pk>/", repartidor.pedido, name="repartidor_pedido"),
    path("repartidor/pedidos/<int:pk>/estado/", repartidor.estado, name="repartidor_estado"),
    path(
        "repartidor/pedidos/<int:pk>/evidencia/",
        repartidor.evidencia,
        name="repartidor_evidencia",
    ),
    path(
        "repartidor/pedidos/<int:pk>/incidencia/",
        repartidor.incidencia,
        name="repartidor_incidencia",
    ),
    path("repartidor/pedidos/<int:pk>/posicion/", repartidor.posicion, name="repartidor_posicion"),
    path("operador/pedidos/", operador.pedidos, name="operador_pedidos"),
    path("operador/pedidos/nuevo/", operador.pedido_form, name="operador_pedido_nuevo"),
    path("operador/pedidos/<int:pk>/", operador.pedido, name="operador_pedido"),
    path("operador/pedidos/<int:pk>/editar/", operador.pedido_form, name="operador_pedido_editar"),
    path("operador/pedidos/<int:pk>/estado/", operador.pedido_estado, name="operador_estado"),
    path("operador/pedidos/<int:pk>/asignar/", operador.pedido_asignar, name="operador_asignar"),
    path("operador/clientes/", operador.clientes, name="operador_clientes"),
    path("operador/flota/", operador.flota, name="operador_flota"),
    path("operador/conversaciones/", operador.chats, name="operador_chats"),
    path(
        "operador/conversaciones/<str:cid>/<str:accion>/",
        operador.chat_accion,
        name="operador_chat_accion",
    ),
    path("gerente/", gerente.indicadores, name="gerente_indicadores"),
    path("gerente/reportes/", gerente.reportes, name="gerente_reportes"),
    path("admin-sistema/usuarios/", administrador.usuarios, name="admin_usuarios"),
    path("admin-sistema/servicios/", administrador.servicios, name="admin_servicios"),
]
