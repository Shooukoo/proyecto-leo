import pytest
from conftest import make_token

from pedidos_api.models import Cliente

URL = "/api/pedidos/"


@pytest.mark.django_db
def test_requiere_autenticacion(api):
    assert api.get(URL).status_code == 401


@pytest.mark.django_db
def test_token_invalido_rechazado(api):
    api.credentials(HTTP_AUTHORIZATION="Bearer basura")
    assert api.get(URL).status_code == 401


@pytest.mark.django_db
def test_refresh_token_no_sirve_como_acceso(api):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(token_type='refresh')}")
    assert api.get(URL).status_code == 401


@pytest.mark.django_db
def test_crud_pedido(operador, pedido_payload):
    creado = operador.post(URL, pedido_payload, format="json")
    assert creado.status_code == 201
    assert creado.json()["estado"] == "creado"
    pk = creado.json()["id"]
    assert operador.get(f"{URL}{pk}/").status_code == 200
    assert operador.patch(f"{URL}{pk}/", {"prioridad": "urgente"}, format="json").status_code == 200
    assert operador.delete(f"{URL}{pk}/").status_code == 204


@pytest.mark.django_db
def test_cliente_sin_ficha_no_puede_escribir(api, pedido_payload):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token('cliente')}")
    assert api.post(URL, pedido_payload, format="json").status_code == 400
    assert api.post("/api/clientes/", {"nombre": "x", "telefono": "1"}).status_code == 403
    assert api.get(URL).status_code == 200


@pytest.mark.django_db
def test_cod_requiere_monto(operador, pedido_payload):
    resp = operador.post(URL, {**pedido_payload, "es_cod": True}, format="json")
    assert resp.status_code == 400
    assert "monto_cod" in resp.json()


@pytest.mark.django_db
def test_origen_distinto_de_destino(operador, pedido_payload):
    pedido_payload["direccion_destino"] = pedido_payload["direccion_origen"]
    assert operador.post(URL, pedido_payload, format="json").status_code == 400


@pytest.mark.django_db
def test_cambio_de_estado_y_historial(operador, pedido_payload):
    pk = operador.post(URL, pedido_payload, format="json").json()["id"]
    ok = operador.post(f"{URL}{pk}/cambiar-estado/", {"estado": "en_ruta"}, format="json")
    assert ok.status_code == 200 and ok.json()["estado"] == "en_ruta"
    malo = operador.post(f"{URL}{pk}/cambiar-estado/", {"estado": "devuelto"}, format="json")
    assert malo.status_code == 400
    historial = operador.get(f"{URL}{pk}/historial/").json()
    assert [h["estado_nuevo"] for h in historial] == ["en_ruta"]


@pytest.mark.django_db
def test_repartidor_puede_cambiar_estado_pero_no_crear(api, operador, pedido_payload):
    asignado = {**pedido_payload, "repartidor_id": 7}
    pk = operador.post(URL, asignado, format="json").json()["id"]
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token('repartidor', user_id=7)}")
    assert api.post(URL, pedido_payload, format="json").status_code == 403
    resp = api.post(f"{URL}{pk}/cambiar-estado/", {"estado": "en_ruta"}, format="json")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_filtros_orden_y_paginacion(operador, pedido_payload):
    for prioridad, peso in [("baja", "1"), ("urgente", "5"), ("alta", "3")]:
        operador.post(
            URL, {**pedido_payload, "prioridad": prioridad, "peso_kg": peso}, format="json"
        )
    assert operador.get(URL, {"prioridad": "urgente"}).json()["count"] == 1
    assert operador.get(URL, {"peso_min": "2"}).json()["count"] == 2
    pesos = [p["peso_kg"] for p in operador.get(URL, {"ordering": "peso_kg"}).json()["results"]]
    assert pesos == ["1.00", "3.00", "5.00"]
    assert len(operador.get(URL, {"page_size": 2}).json()["results"]) == 2
    assert operador.get(URL, {"search": "Caja"}).json()["count"] == 3


@pytest.mark.django_db
def test_cliente_solo_ve_sus_pedidos(operador, api, cliente, pedido_payload):
    cliente.usuario_id = 50
    cliente.save()
    propio = operador.post(URL, pedido_payload, format="json").json()["id"]
    ajeno_cliente = Cliente.objects.create(nombre="Otro", telefono="1", usuario_id=51)
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token('cliente', user_id=50)}")
    assert api.get(URL).json()["count"] == 1
    assert api.get(f"{URL}{propio}/").status_code == 200
    assert api.get("/api/clientes/").json()["count"] == 1
    assert ajeno_cliente.pk not in [c["id"] for c in api.get("/api/clientes/").json()["results"]]


@pytest.mark.django_db
def test_busqueda_por_folio(operador, pedido_payload):
    creado = operador.post(URL, pedido_payload, format="json").json()
    encontrados = operador.get(URL, {"folio": creado["folio"]}).json()
    assert encontrados["count"] == 1 and encontrados["results"][0]["id"] == creado["id"]


def como(api, role, user_id):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(role, user_id=user_id)}")
    return api


@pytest.mark.django_db
def test_repartidor_solo_ve_y_cambia_lo_asignado(operador, api, pedido_payload):
    mio = operador.post(URL, {**pedido_payload, "repartidor_id": 7}, format="json").json()["id"]
    ajeno = operador.post(URL, {**pedido_payload, "repartidor_id": 8}, format="json").json()["id"]
    libre = operador.post(URL, pedido_payload, format="json").json()["id"]
    como(api, "repartidor", 7)
    assert [p["id"] for p in api.get(URL).json()["results"]] == [mio]
    for pk in (ajeno, libre):
        assert api.get(f"{URL}{pk}/").status_code == 404
        resp = api.post(f"{URL}{pk}/cambiar-estado/", {"estado": "en_ruta"}, format="json")
        assert resp.status_code == 404
    assert api.get("/api/clientes/").json()["count"] == 0
    assert api.get("/api/direcciones/").json()["count"] == 0
    detalle = api.get(f"{URL}{mio}/").json()
    assert detalle["destino_detalle"]["calle"] == "Allende"
    assert detalle["recibe"]["nombre"] == "Ana López"


@pytest.mark.django_db
def test_ficha_propia_del_cliente(api, operador, cliente):
    como(api, "cliente", 60)
    assert api.get("/api/clientes/me/").status_code == 404
    datos = {"nombre": "Luis", "telefono": "353", "usuario_id": 99}
    creada = api.post("/api/clientes/me/", datos, format="json")
    assert creada.status_code == 201 and creada.json()["usuario_id"] == 60
    otra = api.post("/api/clientes/me/", {"nombre": "X", "telefono": "1"}, format="json")
    assert otra.status_code == 200 and otra.json()["nombre"] == "Luis"
    como(api, "operador", 1)
    assert api.get("/api/clientes/me/").status_code == 403
    dup = api.post("/api/clientes/", {**datos, "usuario_id": 60}, format="json")
    assert dup.status_code == 400
    # varias fichas sin vincular siguen permitidas
    for _ in range(2):
        sin = api.post("/api/clientes/", {"nombre": "S", "telefono": "1"}, format="json")
        assert sin.status_code == 201


@pytest.mark.django_db
def test_cliente_solicita_envio_solo_con_sus_direcciones(api, cliente, direcciones):
    como(api, "cliente", 61)
    base = {"calle": "Hidalgo", "numero": "1", "colonia": "Centro", "ciudad": "Sahuayo"}
    base["codigo_postal"] = "59000"
    assert api.post("/api/direcciones/", base, format="json").status_code == 400  # sin ficha
    ficha = api.post("/api/clientes/me/", {"nombre": "L", "telefono": "1"}, format="json").json()
    mias = [
        api.post("/api/direcciones/", {**base, "cliente": cliente.pk}, format="json").json()
        for _ in range(2)
    ]
    assert {d["cliente"] for d in mias} == {ficha["id"]}
    envio = {"direccion_origen": mias[0]["id"], "direccion_destino": mias[1]["id"], "peso_kg": "1"}
    ajena = api.post(URL, {**envio, "direccion_destino": direcciones[0].pk}, format="json")
    assert ajena.status_code == 400
    ok = api.post(
        URL,
        {**envio, "cliente": cliente.pk, "repartidor_id": 7, "destinatario_nombre": "Eva"},
        format="json",
    )
    assert ok.status_code == 201
    assert ok.json()["cliente"] == ficha["id"] and ok.json()["repartidor_id"] is None
    assert ok.json()["recibe"]["nombre"] == "Eva"
    pk = ok.json()["id"]
    assert api.patch(f"{URL}{pk}/", {"prioridad": "alta"}, format="json").status_code == 403
    assert api.delete(f"/api/direcciones/{mias[0]['id']}/").status_code == 403


@pytest.mark.django_db
def test_cliente_no_ve_contacto_de_otra_ficha(operador, api, cliente, pedido_payload):
    cliente.usuario_id = 62
    cliente.save()
    otro = Cliente.objects.create(nombre="Secreto", telefono="999")
    destino = operador.post(
        "/api/direcciones/",
        {
            "cliente": otro.pk,
            "calle": "A",
            "numero": "1",
            "colonia": "B",
            "ciudad": "C",
            "codigo_postal": "59000",
        },
        format="json",
    ).json()["id"]
    payload = {**pedido_payload, "direccion_destino": destino}
    pk = operador.post(URL, payload, format="json").json()["id"]
    assert operador.get(f"{URL}{pk}/").json()["recibe"]["nombre"] == "Secreto"
    como(api, "cliente", 62)
    assert api.get(f"{URL}{pk}/").json()["recibe"] == {"nombre": "", "telefono": ""}


@pytest.mark.django_db
def test_avisos_y_metricas(operador, api, cliente, pedido_payload):
    cliente.usuario_id = 63
    cliente.save()
    pk = operador.post(URL, {**pedido_payload, "repartidor_id": 7}, format="json").json()["id"]
    operador.post(URL, pedido_payload, format="json")
    for estado in ("en_ruta", "entregado"):
        operador.post(f"{URL}{pk}/cambiar-estado/", {"estado": estado}, format="json")
    m = operador.get(f"{URL}metricas/", {"ciudad": "morelia"}).json()
    assert m["total"] == 2 and m["sin_repartidor"] == 1 and m["tasa_exito"] == 100.0
    assert m["horas_promedio_entrega"] == 0.0
    assert m["por_repartidor"][0]["por_estado"] == {"entregado": 1}
    assert m["por_ciudad"] == [{"ciudad": "Morelia", "total": 2}]
    assert [(d["total"], d["entregados"]) for d in m["por_dia"]] == [(2, 1)]
    assert operador.get(f"{URL}metricas/", {"desde": "mal"}).status_code == 400
    assert operador.get(URL, {"sin_repartidor": "true"}).json()["count"] == 1
    como(api, "cliente", 63)
    assert [a["estado_nuevo"] for a in api.get(f"{URL}avisos/").json()] == ["entregado", "en_ruta"]
    assert api.get(f"{URL}metricas/").status_code == 403
    como(api, "cliente", 64)
    assert api.get(f"{URL}avisos/").json() == []
