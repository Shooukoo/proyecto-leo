from datetime import date

import pytest
import requests
from conftest import CONVERSACION, Respuesta, pedido, token, usuario
from django.core.files.uploadedfile import SimpleUploadedFile

from web_app.dominio import ordenar_ruta
from web_app.templatetags.formato import mensaje
from web_app.views.gerente import grafica_diaria

PANTALLAS = {
    "cliente": [
        "/cliente/",
        "/cliente/pedidos/5/",
        "/cliente/nuevo/",
        "/cliente/direcciones/",
        "/cliente/direcciones/nueva/",
        "/cliente/chat/",
        "/cliente/avisos/",
        "/cuenta/",
    ],
    "repartidor": [
        "/repartidor/",
        "/repartidor/historial/",
        "/repartidor/historial/?estado=entregado",
        "/cuenta/",
        "/repartidor/pedidos/5/",
        "/repartidor/pedidos/5/evidencia/",
        "/repartidor/pedidos/5/incidencia/",
    ],
    "operador": [
        "/operador/",
        "/operador/pedidos/",
        "/operador/pedidos/nuevo/?cliente=9",
        "/operador/pedidos/5/",
        "/operador/pedidos/5/editar/",
        "/operador/clientes/",
        "/operador/clientes/9/",
        "/operador/clientes/nuevo/",
        "/operador/clientes/9/editar/",
        "/operador/clientes/9/direcciones/nueva/",
        "/operador/direcciones/1/editar/",
        "/operador/por-asignar/",
        "/operador/flota/",
        "/cuenta/",
        "/operador/conversaciones/?c=abc123",
    ],
    "gerente": [
        "/gerente/",
        "/gerente/reportes/",
        "/gerente/reportes/?reporte=desempeno",
        "/gerente/reportes/?reporte=repartidor",
        "/gerente/reportes/?reporte=asistente&desde=2026-10-01",
    ],
    "admin_sistema": [
        "/admin-sistema/usuarios/",
        "/admin-sistema/usuarios/nuevo/",
        "/admin-sistema/usuarios/1/",
        "/admin-sistema/servicios/",
    ],
}


@pytest.mark.parametrize("rol,url", [(r, u) for r, urls in PANTALLAS.items() for u in urls])
def test_cada_pantalla_se_dibuja(entrar, rol, url):
    assert entrar(rol).get(url).status_code == 200


@pytest.mark.parametrize("url", ["/entrar/", "/registro/"])
def test_pantallas_publicas(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize(
    "rol,destino",
    [
        ("cliente", "/cliente/"),
        ("repartidor", "/repartidor/"),
        ("operador", "/operador/"),
        ("gerente", "/gerente/"),
        ("admin_sistema", "/admin-sistema/usuarios/"),
    ],
)
def test_inicio_segun_rol(entrar, rol, destino):
    assert entrar(rol).get("/").url == destino


def test_acceso_por_rol(client, entrar):
    assert client.get("/operador/pedidos/").url == "/entrar/"
    sesion = entrar("cliente")
    for url in ("/operador/pedidos/", "/admin-sistema/usuarios/", "/repartidor/", "/gerente/"):
        assert sesion.get(url).status_code == 403


def test_credenciales_incorrectas(client, backend):
    backend.fijas["POST", "/api/auth/login/"] = [Respuesta(401, {"detail": "no"})]
    resp = client.post("/entrar/", {"email": "a@b.com", "password": "x"})
    assert resp.status_code == 200 and "incorrectos" in resp.content.decode()


def test_refresca_el_token_ante_401_y_toma_el_rol_nuevo(entrar, backend):
    sesion = entrar("operador")
    ok = Respuesta(200, backend.rutas["/api/pedidos/5/"])
    backend.fijas["GET", "/api/pedidos/5/"] = [Respuesta(401, {}), ok]
    backend.fijas["POST", "/api/auth/refresh/"] = [
        Respuesta(200, {"access": token("gerente"), "refresh": "r2"})
    ]
    assert sesion.get("/operador/pedidos/5/").status_code == 200
    assert sesion.session["refresh"] == "r2" and sesion.session["usuario"]["rol"] == "gerente"


def test_sesion_vencida_manda_a_entrar(entrar, backend):
    sesion = entrar("operador")
    backend.fijas["GET", "/api/pedidos/5/"] = [Respuesta(401, {})]
    backend.fijas["POST", "/api/auth/refresh/"] = [Respuesta(401, {})]
    assert sesion.get("/operador/pedidos/5/").url == "/entrar/"
    assert "usuario" not in sesion.session


def test_servicio_caido_muestra_aviso(entrar, monkeypatch):
    sesion = entrar("operador")

    def caido(*a, **k):
        raise requests.ConnectionError

    monkeypatch.setattr("web_app.api.requests.request", caido)
    resp = sesion.get("/operador/pedidos/")
    assert resp.status_code == 424 and "no está disponible" in resp.content.decode()


def test_reenvia_la_ip_del_usuario_a_auth(client, backend):
    client.post("/entrar/", {"email": "cliente@example.com", "password": "x"})
    assert backend.llamadas[0][3]["X-Forwarded-For"] == "127.0.0.1"


def test_contenido_de_usuarios_sale_escapado(entrar):
    html = entrar("operador").get("/operador/conversaciones/?c=abc123").content.decode()
    assert CONVERSACION["mensajes"][0]["texto"] not in html and "&lt;b&gt;hola" in html


def test_cliente_sin_ficha(entrar, backend):
    sesion = entrar("cliente")
    backend.fijas["GET", "/api/clientes/me/"] = [Respuesta(404, {})]
    assert "aún no está vinculada" in sesion.get("/cliente/").content.decode()


def test_registro_crea_cuenta_y_ficha(client, backend):
    backend.fijas["POST", "/api/auth/login/"] = [
        Respuesta(200, {"access": token("cliente"), "refresh": "r", "user": usuario("cliente")})
    ]
    datos = {
        "first_name": "Ana",
        "last_name": "L",
        "email": "cliente@example.com",
        "telefono": "353",
        "password": "una-clave-larga",
    }
    assert client.post("/registro/", datos).status_code == 302
    rutas = [r for m, r, _, _ in backend.llamadas if m == "POST"]
    assert rutas == ["/api/auth/register/", "/api/auth/login/", "/api/clientes/me/"]


def test_entrega_guarda_evidencia_antes_de_cerrar(entrar, backend):
    sesion = entrar("repartidor")
    foto = SimpleUploadedFile("f.jpg", b"\xff\xd8\xff" + b"0" * 10)
    datos = {"recibe": "Eva", "latitud": "19.9", "longitud": "-102.7", "foto": foto}
    assert sesion.post("/repartidor/pedidos/5/evidencia/", datos).status_code == 302
    assert backend.escrituras() == [
        ("POST", "/api/eventos/"),
        ("POST", "/api/pedidos/5/cambiar-estado/"),
        ("POST", "/api/ubicaciones/"),
    ]
    evento = next(j for m, r, j, _ in backend.llamadas if r == "/api/eventos/" and m == "POST")
    assert evento["datos"]["foto"].startswith("data:image/jpeg;base64,")


def test_entrega_no_cierra_si_falla_la_evidencia_o_la_foto(entrar, backend):
    sesion = entrar("repartidor")
    mala = SimpleUploadedFile("f.jpg", b"<svg/>")
    sesion.post("/repartidor/pedidos/5/evidencia/", {"recibe": "Eva", "foto": mala})
    assert backend.escrituras() == []
    backend.fijas["POST", "/api/eventos/"] = [Respuesta(400, {"datos": "mal"})]
    resp = sesion.post("/repartidor/pedidos/5/evidencia/", {"recibe": "Eva"})
    assert resp.status_code == 200
    assert backend.escrituras() == [("POST", "/api/eventos/")]


def test_incidencia_registra_evento_y_estado(entrar, backend):
    sesion = entrar("repartidor")
    sesion.post("/repartidor/pedidos/5/incidencia/", {"motivo": "Nadie en casa"})
    assert backend.escrituras() == [
        ("POST", "/api/eventos/"),
        ("POST", "/api/pedidos/5/cambiar-estado/"),
    ]


def test_solicitud_de_envio_y_errores_de_la_api(entrar, backend):
    sesion = entrar("cliente")
    envio = {
        "accion": "envio",
        "direccion_origen": "1",
        "direccion_destino": "2",
        "peso_kg": "1.5",
        "prioridad": "normal",
    }
    assert sesion.post("/cliente/nuevo/", envio).url == "/cliente/pedidos/5/"
    backend.fijas["POST", "/api/pedidos/"] = [Respuesta(400, {"peso_kg": ["Demasiado."]})]
    assert "Demasiado." in sesion.post("/cliente/nuevo/", envio).content.decode()


def test_acciones_de_gestion(entrar, backend):
    sesion = entrar("operador")
    sesion.post("/operador/pedidos/5/asignar/", {"repartidor_id": ""})
    sesion.post("/operador/pedidos/5/estado/", {"estado": "entregado"})
    sesion.post("/operador/conversaciones/abc123/responder/", {"mensaje": "hola"})
    sesion.post("/operador/conversaciones/abc123/borrar/")
    assert backend.escrituras() == [
        ("PATCH", "/api/pedidos/5/"),
        ("POST", "/api/pedidos/5/cambiar-estado/"),
        ("POST", "/api/conversaciones/abc123/responder/"),
    ]


def test_salir_invalida_el_refresh(entrar, backend):
    sesion = entrar("operador")
    assert sesion.get("/salir/").status_code == 405
    assert sesion.post("/salir/").url == "/entrar/"
    assert backend.llamadas[-1][1] == "/api/auth/logout/"


def test_csv_neutraliza_formulas(entrar, backend):
    sesion = entrar("gerente")
    backend.rutas["/api/users/repartidores/"]["results"][0]["first_name"] = "=1+1"
    resp = sesion.get("/gerente/reportes/?reporte=repartidor&formato=csv")
    assert resp["Content-Type"].startswith("text/csv")
    assert "'=1+1" in resp.content.decode()


def test_orden_de_ruta():
    def p(id, prioridad, colonia, lat=None):
        destino = {"colonia": colonia, "ciudad": "S", "latitud": lat, "longitud": lat}
        return pedido(id=id, prioridad=prioridad, destino_detalle=destino)

    ruta = ordenar_ruta(
        [
            p(1, "normal", "B"),
            p(2, "urgente", "Z"),
            p(3, "normal", "A"),
            p(4, "normal", "x", "10"),
            p(5, "normal", "x", "30"),
            p(6, "normal", "x", "11"),
        ]
    )
    assert [x["id"] for x in ruta] == [2, 4, 6, 5, 3, 1]


def test_salir_con_access_vencido_invalida_el_refresh_rotado(entrar, backend):
    sesion = entrar("operador")
    backend.fijas["POST", "/api/auth/logout/"] = [
        Respuesta(401, {}),
        Respuesta(400, {"refresh": "Token inválido."}),
        Respuesta(204),
    ]
    backend.fijas["POST", "/api/auth/refresh/"] = [
        Respuesta(200, {"access": token("operador"), "refresh": "r2"})
    ]
    sesion.post("/salir/")
    assert backend.llamadas[-1][2] == {"refresh": "r2"}
    assert "usuario" not in sesion.session


def test_grafica_diaria_escala_para_caber():
    hoy = date(2026, 10, 30)
    dias, por_punto = grafica_diaria([{"fecha": "2026-10-30", "total": 25, "entregados": 9}], hoy)
    assert len(dias) == 30 and por_punto == 3
    assert dias[-1]["pico"] and dias[-1]["puntos"] == ["lleno"] * 3 + [""] * 6
    assert dias[0]["puntos"] == ["base"] and not dias[0]["pico"]


def test_mensajes_del_chat_solo_admiten_negritas():
    salida = mensaje("**Pedido** `a-1` <img src=x onerror=y> **<b>**")
    assert salida == (
        "<strong>Pedido</strong> a-1 &lt;img src=x onerror=y&gt; <strong>&lt;b&gt;</strong>"
    )


def test_direccion_del_cliente_vuelve_al_envio(entrar, backend):
    sesion = entrar("cliente")
    datos = {
        "calle": "Juárez",
        "numero": "4",
        "colonia": "Centro",
        "ciudad": "Sahuayo",
        "codigo_postal": "59000",
        "estado": "Michoacán",
    }
    assert sesion.post("/cliente/direcciones/nueva/", datos).url == "/cliente/direcciones/"
    resp = sesion.post("/cliente/direcciones/nueva/?siguiente=envio", datos)
    assert resp.url == "/cliente/nuevo/"
    enviado = next(j for m, r, j, _ in backend.llamadas if r == "/api/direcciones/")
    assert "latitud" not in enviado and "cliente" not in enviado


def test_operador_edita_direccion_y_vuelve_al_cliente(entrar, backend):
    sesion = entrar("operador")
    datos = {
        "calle": "Madero",
        "numero": "12",
        "colonia": "Centro",
        "ciudad": "Sahuayo",
        "codigo_postal": "59000",
        "estado": "Michoacán",
        "latitud": "20.05",
    }
    assert sesion.post("/operador/direcciones/1/editar/", datos).url == "/operador/clientes/9/"
    assert sesion.post("/operador/clientes/9/direcciones/nueva/", datos).status_code == 302
    assert backend.escrituras() == [("PATCH", "/api/direcciones/1/"), ("POST", "/api/direcciones/")]
    alta = [j for m, r, j, _ in backend.llamadas if m == "POST" and r == "/api/direcciones/"][0]
    assert alta["cliente"] == 9 and alta["latitud"] == "20.05"


def test_asignar_desde_por_asignar_regresa_a_la_bandeja(entrar, backend):
    sesion = entrar("operador")
    datos = {"repartidor_id": "7", "volver": "por_asignar"}
    assert sesion.post("/operador/pedidos/5/asignar/", datos).url == "/operador/por-asignar/"
    assert sesion.post("/operador/pedidos/5/asignar/", {"repartidor_id": "7"}).url == (
        "/operador/pedidos/5/"
    )


def test_alta_y_edicion_de_usuarios(entrar, backend):
    sesion = entrar("admin_sistema")
    datos = {"email": "n@example.com", "rol": "operador", "password": "", "is_active": "on"}
    assert sesion.post("/admin-sistema/usuarios/1/", datos).url == "/admin-sistema/usuarios/"
    assert sesion.post("/admin-sistema/usuarios/nuevo/", datos).url == "/admin-sistema/usuarios/"
    assert backend.escrituras() == [("PATCH", "/api/users/1/"), ("POST", "/api/users/")]
    patch = next(j for m, r, j, _ in backend.llamadas if m == "PATCH")
    assert "password" not in patch


def test_resumen_sigue_si_tracking_esta_caido(entrar, backend):
    sesion = entrar("operador")
    backend.fijas["GET", "/api/ubicaciones/ultimas/"] = [Respuesta(503, {"detail": "caído"})]
    resp = sesion.get("/operador/")
    assert resp.status_code == 200 and "caído" in resp.content.decode()


def test_navegacion_marca_la_seccion_del_detalle(entrar):
    html = entrar("operador").get("/operador/clientes/9/").content.decode()
    assert 'href="/operador/clientes/" aria-current="page"' in html
