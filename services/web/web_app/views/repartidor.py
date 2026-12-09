import base64

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..api import ApiError
from ..dominio import ESTADOS, TRANSICIONES, ordenar_ruta
from ..formularios import EntregaForm, IncidenciaForm, PosicionForm, aplicar_errores
from ..sesion import requiere_rol

solo_repartidor = requiere_rol("repartidor")
ABIERTOS = ("creado", "en_ruta", "incidencia")
MAX_FOTO = 1_100_000  # bytes; tracking rechaza lo que exceda su límite en base64
MOTIVOS = ["Nadie en casa", "Dirección errónea", "Paquete dañado"]


def _pedido(request, pk):
    return request.api.get("pedidos", f"/api/pedidos/{pk}/")


def _cambiar(request, pk, estado, comentario=""):
    request.api.post(
        "pedidos",
        f"/api/pedidos/{pk}/cambiar-estado/",
        {"estado": estado, "comentario": comentario[:255]},
    )


CERRADOS = ("entregado", "devuelto")


@solo_repartidor
def ruta(request):
    todos = request.api.todos("pedidos", "/api/pedidos/")
    paradas = ordenar_ruta([p for p in todos if p["estado"] in ABIERTOS])
    return render(
        request,
        "repartidor/ruta.html",
        {
            "pedidos": paradas,
            "siguiente": next((p for p in paradas if p["estado"] == "en_ruta"), None),
            "cobro": sum(float(p["monto_cod"] or 0) for p in paradas if p["es_cod"]),
            "entregados": sum(p["estado"] == "entregado" for p in todos),
        },
    )


@solo_repartidor
def historial(request):
    filtro = request.GET.get("estado", "")
    estados = (filtro,) if filtro in CERRADOS else CERRADOS
    todos = request.api.todos("pedidos", "/api/pedidos/")
    cerrados = [p for p in todos if p["estado"] in estados]
    cerrados.sort(key=lambda p: p["actualizado"], reverse=True)
    return render(
        request,
        "repartidor/historial.html",
        {"pedidos": cerrados, "filtro": filtro, "estados": {e: ESTADOS[e] for e in CERRADOS}},
    )


def _actual(request, estado, destino):
    datos = request.api.get("pedidos", "/api/pedidos/", estado=estado)["results"]
    if not datos:
        messages.info(request, f"No tienes pedidos en estado {ESTADOS[estado].lower()}.")
        return redirect("repartidor_ruta")
    return redirect(destino, pk=ordenar_ruta(datos)[0]["id"])


@solo_repartidor
def entrega_actual(request):
    return _actual(request, "en_ruta", "repartidor_pedido")


@solo_repartidor
def incidencia_actual(request):
    if request.api.get("pedidos", "/api/pedidos/", estado="incidencia")["results"]:
        return _actual(request, "incidencia", "repartidor_incidencia")
    return _actual(request, "en_ruta", "repartidor_incidencia")


@solo_repartidor
def pedido(request, pk):
    return render(request, "repartidor/pedido.html", {"pedido": _pedido(request, pk)})


@solo_repartidor
@require_POST
def estado(request, pk):
    nuevo = request.POST.get("estado")
    try:
        _cambiar(request, pk, nuevo)
    except ApiError as e:
        messages.error(request, str(e))
        return redirect("repartidor_pedido", pk=pk)
    if nuevo == "en_ruta":
        try:
            request.api.post("tracking", "/api/eventos/", {"tipo": "inicio_ruta", "pedido_id": pk})
        except ApiError:
            messages.error(request, "La ruta inició, pero no se registró el evento.")
        return redirect("repartidor_pedido", pk=pk)
    messages.success(request, "Estado actualizado.")
    return redirect("repartidor_ruta")


def _data_url(archivo):
    if archivo.size > MAX_FOTO:
        return None
    contenido = archivo.read()
    for firma, tipo in ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png")):
        if contenido.startswith(firma):
            return f"data:image/{tipo};base64," + base64.b64encode(contenido).decode()
    return None


@solo_repartidor
def evidencia(request, pk):
    datos_pedido = _pedido(request, pk)
    if datos_pedido["estado"] != "en_ruta":
        messages.info(request, "Solo se registra la entrega de un pedido en ruta.")
        return redirect("repartidor_pedido", pk=pk)
    form = EntregaForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        d = form.cleaned_data
        datos = {k: d[k] for k in ("recibe", "comentario", "firma") if d[k]}
        punto = None
        if d["latitud"] is not None and d["longitud"] is not None:
            punto = {"latitud": d["latitud"], "longitud": d["longitud"]}
            datos.update(punto)
        if d["foto"]:
            datos["foto"] = _data_url(d["foto"])
            if datos["foto"] is None:
                form.add_error("foto", "Usa una foto JPEG o PNG de menos de 1 MB.")
        if not form.errors:
            try:
                # Primero la evidencia: si falla, el pedido sigue en ruta y se puede reintentar.
                request.api.post(
                    "tracking",
                    "/api/eventos/",
                    {"tipo": "entrega", "pedido_id": pk, "datos": datos},
                )
                _cambiar(request, pk, "entregado", d["comentario"])
            except ApiError as e:
                aplicar_errores(form, e)
            else:
                if punto:
                    try:
                        request.api.post(
                            "tracking", "/api/ubicaciones/", {**punto, "pedido_id": pk}
                        )
                    except ApiError:
                        messages.error(request, "La ubicación no se pudo guardar aparte.")
                messages.success(request, f"Pedido #{pk} entregado.")
                return redirect("repartidor_ruta")
    return render(request, "repartidor/evidencia.html", {"pedido": datos_pedido, "form": form})


@solo_repartidor
def incidencia(request, pk):
    datos_pedido = _pedido(request, pk)
    form = IncidenciaForm(request.POST or None)
    if datos_pedido["estado"] == "en_ruta" and form.is_valid():
        d = form.cleaned_data
        try:
            request.api.post(
                "tracking", "/api/eventos/", {"tipo": "incidencia", "pedido_id": pk, "datos": d}
            )
            comentario = " — ".join(x for x in (d["motivo"], d["comentario"]) if x)
            _cambiar(request, pk, "incidencia", comentario)
        except ApiError as e:
            aplicar_errores(form, e)
        else:
            messages.success(request, "Incidencia reportada.")
            return redirect("repartidor_ruta")
    return render(
        request,
        "repartidor/incidencia.html",
        {
            "pedido": datos_pedido,
            "form": form,
            "motivos": MOTIVOS,
            "siguientes": TRANSICIONES.get(datos_pedido["estado"], []),
        },
    )


@solo_repartidor
@require_POST
def posicion(request, pk):
    form = PosicionForm(request.POST)
    if not form.is_valid() or _pedido(request, pk)["estado"] != "en_ruta":
        return HttpResponse(status=400)
    request.api.post("tracking", "/api/ubicaciones/", {**form.cleaned_data, "pedido_id": pk})
    return HttpResponse(status=204)
