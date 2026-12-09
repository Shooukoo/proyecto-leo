import base64
import json

import pytest

ROLES = {"cliente": 50, "repartidor": 7, "operador": 3, "gerente": 2, "admin_sistema": 1}


def token(rol):
    cuerpo = base64.urlsafe_b64encode(json.dumps({"role": rol}).encode()).decode().rstrip("=")
    return f"x.{cuerpo}.x"


def usuario(rol):
    return {
        "id": ROLES[rol],
        "email": f"{rol}@example.com",
        "first_name": rol.capitalize(),
        "last_name": "",
        "telefono": "353",
        "rol": rol,
        "is_active": True,
    }


DIRECCION = {
    "id": 1,
    "cliente": 9,
    "calle": "Madero",
    "numero": "10",
    "colonia": "Centro",
    "ciudad": "Sahuayo",
    "estado": "Michoacán",
    "codigo_postal": "59000",
    "referencias": "",
    "latitud": None,
    "longitud": None,
}


def pedido(**cambios):
    return {
        "id": 5,
        "folio": "3f2b0c1e-7a54-4c1c-9a3d-2f6f5b5a1c11",
        "cliente": 9,
        "cliente_nombre": "Ana",
        "direccion_origen": 1,
        "direccion_destino": 2,
        "origen_detalle": DIRECCION,
        "destino_detalle": DIRECCION,
        "recibe": {"nombre": "Eva", "telefono": "353"},
        "descripcion": "Caja",
        "destinatario_nombre": "",
        "destinatario_telefono": "",
        "peso_kg": "2.50",
        "prioridad": "alta",
        "estado": "en_ruta",
        "es_cod": True,
        "monto_cod": "120.00",
        "repartidor_id": 7,
        "creado": "2026-10-01T10:00:00Z",
        "actualizado": "2026-10-01T10:00:00Z",
    } | cambios


CLIENTE = {
    "id": 9,
    "nombre": "Ana",
    "telefono": "353",
    "email": "",
    "usuario_id": 50,
    "creado": "2026-10-01T10:00:00Z",
    "direcciones": [DIRECCION, DIRECCION | {"id": 2}],
}
CONVERSACION = {
    "id": "abc123",
    "usuario_id": 50,
    "estado": "escalada",
    "mensajes": [
        {"rol": "usuario", "texto": "<b>hola</b>", "timestamp": "2026-10-01T10:00:00Z"},
        {"rol": "agente", "texto": "Soy Ana", "timestamp": "2026-10-01T10:01:00Z"},
    ],
    "creado": "2026-10-01T10:00:00Z",
    "actualizado": "2026-10-01T10:01:00Z",
}
UBICACION = {
    "id": "u1",
    "repartidor_id": 7,
    "pedido_id": 5,
    "latitud": 19.9,
    "longitud": -102.7,
    "timestamp": "2026-10-01T10:00:00Z",
}


def lista(*items):
    return {"count": len(items), "page_size": 20, "results": list(items)}


class Respuesta:
    def __init__(self, status, data=None):
        self.status_code, self.data, self.ok = status, data, status < 400

    def json(self):
        if self.data is None:
            raise ValueError
        return self.data


class Backend:
    """APIs simuladas: respuestas por (método, ruta) y registro de llamadas."""

    def __init__(self):
        self.llamadas = []
        self.fijas = {}
        self.rutas = {
            "/api/users/repartidores/": lista(usuario("repartidor")),
            "/api/users/": lista(usuario("operador")),
            "/api/users/1/": usuario("admin_sistema"),
            "/api/pedidos/": lista(pedido()),
            "/api/pedidos/5/": pedido(),
            "/api/pedidos/5/historial/": [
                {
                    "estado_anterior": "creado",
                    "estado_nuevo": "en_ruta",
                    "usuario_id": 3,
                    "comentario": "",
                    "fecha": "2026-10-01T11:00:00Z",
                }
            ],
            "/api/pedidos/avisos/": [
                {
                    "id": 1,
                    "pedido": 5,
                    "estado_nuevo": "en_ruta",
                    "comentario": "",
                    "fecha": "2026-10-01T11:00:00Z",
                }
            ],
            "/api/pedidos/metricas/": {
                "total": 1,
                "sin_repartidor": 0,
                "por_estado": {
                    "creado": 0,
                    "en_ruta": 1,
                    "entregado": 0,
                    "incidencia": 0,
                    "devuelto": 0,
                },
                "tasa_exito": None,
                "horas_promedio_entrega": None,
                "por_repartidor": [{"repartidor_id": 7, "total": 1, "por_estado": {"en_ruta": 1}}],
                "por_ciudad": [{"ciudad": "=HYPERLINK(1)", "total": 1}],
                "por_dia": [],
            },
            "/api/clientes/": lista(CLIENTE),
            "/api/clientes/9/": CLIENTE,
            "/api/direcciones/1/": DIRECCION,
            "/api/clientes/me/": CLIENTE,
            "/api/ubicaciones/ultima/": UBICACION,
            "/api/ubicaciones/ultimas/": [UBICACION],
            "/api/eventos/": lista(
                {
                    "tipo": "entrega",
                    "timestamp": "2026-10-01T10:00:00Z",
                    "datos": {"recibe": "Eva", "foto": "data:image/png;base64,AAAA"},
                }
            ),
            "/api/conversaciones/": lista(CONVERSACION),
            "/api/conversaciones/abc123/": CONVERSACION,
            "/health/": {"status": "ok"},
        }

    def __call__(self, metodo, url, headers=None, timeout=None, params=None, json=None):
        ruta = "/" + url.split("/", 3)[3]
        self.llamadas.append((metodo, ruta, json, headers))
        if (metodo, ruta) in self.fijas:
            cola = self.fijas[metodo, ruta]
            return cola.pop(0) if len(cola) > 1 else cola[0]
        if ruta == "/api/auth/login/":
            rol = json["email"].split("@")[0]
            return Respuesta(200, {"access": token(rol), "refresh": "r1", "user": usuario(rol)})
        if metodo == "GET":
            return Respuesta(200, self.rutas[ruta]) if ruta in self.rutas else Respuesta(404, {})
        return Respuesta(201, {"id": 5, "conversation_id": "abc123"})

    def escrituras(self):
        return [(m, r) for m, r, _, _ in self.llamadas if m != "GET" and "/auth/" not in r]


@pytest.fixture
def backend(monkeypatch):
    falso = Backend()
    monkeypatch.setattr("web_app.api.requests.request", falso)
    monkeypatch.setattr(
        "web_app.views.administrador.requests.get", lambda url, timeout: Respuesta(200, {})
    )
    return falso


@pytest.fixture
def entrar(client, backend):
    def _entrar(rol):
        resp = client.post("/entrar/", {"email": f"{rol}@example.com", "password": "x"})
        assert resp.status_code == 302
        return client

    return _entrar
