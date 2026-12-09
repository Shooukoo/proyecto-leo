from django.urls import path

from .views import acceso, administrador, cliente, gerente, operador, repartidor

urlpatterns = [
    # Acceso y cuenta (todos los roles)
    path("", acceso.inicio, name="inicio"),
    path("entrar/", acceso.entrar, name="entrar"),
    path("registro/", acceso.registro, name="registro"),
    path("salir/", acceso.salir, name="salir"),
    path("cuenta/", acceso.cuenta, name="cuenta"),
    # Cliente
    path("cliente/", cliente.pedidos, name="cliente_pedidos"),
    path("cliente/ficha/", cliente.ficha, name="cliente_ficha"),
    path("cliente/pedidos/<int:pk>/", cliente.pedido, name="cliente_pedido"),
    path("cliente/nuevo/", cliente.nuevo, name="cliente_nuevo"),
    path("cliente/direcciones/", cliente.direcciones, name="cliente_direcciones"),
    path("cliente/direcciones/nueva/", cliente.direccion_nueva, name="cliente_direccion_nueva"),
    path("cliente/chat/", cliente.chat, name="cliente_chat"),
    path("cliente/avisos/", cliente.avisos, name="cliente_avisos"),
    # Repartidor
    path("repartidor/", repartidor.ruta, name="repartidor_ruta"),
    path("repartidor/historial/", repartidor.historial, name="repartidor_historial"),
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
    # Operación
    path("operador/", operador.resumen, name="operador_resumen"),
    path("operador/pedidos/", operador.pedidos, name="operador_pedidos"),
    path("operador/pedidos/nuevo/", operador.pedido_form, name="operador_pedido_nuevo"),
    path("operador/pedidos/<int:pk>/", operador.pedido, name="operador_pedido"),
    path("operador/pedidos/<int:pk>/editar/", operador.pedido_form, name="operador_pedido_editar"),
    path("operador/pedidos/<int:pk>/estado/", operador.pedido_estado, name="operador_estado"),
    path("operador/pedidos/<int:pk>/asignar/", operador.pedido_asignar, name="operador_asignar"),
    path("operador/por-asignar/", operador.por_asignar, name="operador_por_asignar"),
    path("operador/flota/", operador.flota, name="operador_flota"),
    # Clientes y sus direcciones
    path("operador/clientes/", operador.clientes, name="operador_clientes"),
    path("operador/clientes/nuevo/", operador.cliente_form, name="operador_cliente_nuevo"),
    path("operador/clientes/<int:pk>/", operador.cliente, name="operador_cliente"),
    path(
        "operador/clientes/<int:pk>/editar/",
        operador.cliente_form,
        name="operador_cliente_editar",
    ),
    path(
        "operador/clientes/<int:cliente>/direcciones/nueva/",
        operador.direccion_form,
        name="operador_direccion_nueva",
    ),
    path(
        "operador/direcciones/<int:pk>/editar/",
        operador.direccion_form,
        name="operador_direccion_editar",
    ),
    # Atención
    path("operador/conversaciones/", operador.chats, name="operador_chats"),
    path(
        "operador/conversaciones/<str:cid>/<str:accion>/",
        operador.chat_accion,
        name="operador_chat_accion",
    ),
    # Análisis
    path("gerente/", gerente.indicadores, name="gerente_indicadores"),
    path("gerente/reportes/", gerente.reportes, name="gerente_reportes"),
    # Sistema
    path("admin-sistema/usuarios/", administrador.usuarios, name="admin_usuarios"),
    path("admin-sistema/usuarios/nuevo/", administrador.usuario_form, name="admin_usuario_nuevo"),
    path("admin-sistema/usuarios/<int:pk>/", administrador.usuario_form, name="admin_usuario"),
    path("admin-sistema/servicios/", administrador.servicios, name="admin_servicios"),
]
