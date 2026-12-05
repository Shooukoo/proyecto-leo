from datetime import timedelta

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from ..api import ApiError
from ..dominio import ESTADOS, TRANSICIONES, nombre_usuario, texto_direccion
from ..formularios import ClienteForm, DireccionForm, PedidoForm, aplicar_errores
from ..sesion import GESTION, requiere_rol
from .comun import pagina

SIN_SENAL = timedelta(minutes=30)
gestion = requiere_rol(*GESTION)


def repartidores(api):
    return {u["id"]: nombre_usuario(u) for u in api.todos("auth", "/api/users/repartidores/")}


@gestion
def pedidos(request):
    filtros = {k: request.GET.get(k, "") for k in ("search", "estado", "page")}
    datos = request.api.get("pedidos", "/api/pedidos/", **{k: v for k, v in filtros.items() if v})
    conteo = request.api.get("pedidos", "/api/pedidos/metricas/")
    return render(
        request,
        "operador/pedidos.html",
        {
            "pagina": pagina(request, datos),
            "filtros": filtros,
            "total": conteo["total"],
            "pestanas": [
                {"clave": k, "texto": v, "total": conteo["por_estado"][k]}
                for k, v in ESTADOS.items()
            ],
            "repartidores": repartidores(request.api),
        },
    )


@gestion
def pedido_form(request, pk=None):
    """Alta y edición. El cliente se elige primero porque acota las direcciones de origen."""
    api = request.api
    pedido = api.get("pedidos", f"/api/pedidos/{pk}/") if pk else None
    clientes = api.todos("pedidos", "/api/clientes/", ordering="nombre")
    elegido = request.POST.get("cliente") or request.GET.get("cliente")
    elegido = elegido or (str(pedido["cliente"]) if pedido else "")
    cliente = next((c for c in clientes if str(c["id"]) == elegido), None)

    opciones = dict(
        origenes=[(d["id"], texto_direccion(d)) for d in cliente["direcciones"]] if cliente else [],
        destinos=[
            (d["id"], f"{c['nombre']} — {texto_direccion(d)}")
            for c in clientes
            for d in c["direcciones"]
        ],
        repartidores=list(repartidores(api).items()),
    )
    if pedido and pedido["repartidor_id"]:
        ids = [i for i, _ in opciones["repartidores"]]
        if pedido["repartidor_id"] not in ids:  # asignado a alguien ya inactivo
            opciones["repartidores"].append(
                (pedido["repartidor_id"], f"Usuario #{pedido['repartidor_id']}")
            )
    if request.method == "POST":
        form = PedidoForm(request.POST, **opciones)
        if not cliente:
            form.add_error(None, "Elige un cliente.")
        elif form.is_valid():
            datos = {**form.datos(), "cliente": cliente["id"]}
            try:
                if pk:
                    api.patch("pedidos", f"/api/pedidos/{pk}/", datos)
                else:
                    pk = api.post("pedidos", "/api/pedidos/", datos)["id"]
                messages.success(request, "Pedido guardado.")
                return redirect("operador_pedido", pk=pk)
            except ApiError as e:
                aplicar_errores(form, e)
    else:
        form = PedidoForm(initial=pedido, **opciones)
    return render(
        request,
        "operador/pedido_form.html",
        {"form": form, "clientes": clientes, "cliente": cliente, "pedido": pedido},
    )


@gestion
def pedido(request, pk):
    api = request.api
    datos = api.get("pedidos", f"/api/pedidos/{pk}/")
    contexto = {
        "pedido": datos,
        "repartidores": repartidores(api),
        "siguientes": TRANSICIONES.get(datos["estado"], []),
        "historial": api.get("pedidos", f"/api/pedidos/{pk}/historial/"),
    }
    try:  # tracking caído no debe impedir operar el pedido
        contexto["ubicacion"] = api.opcional("tracking", "/api/ubicaciones/ultima/", pedido_id=pk)
        contexto["eventos"] = api.get("tracking", "/api/eventos/", pedido_id=pk)["results"]
    except ApiError as e:
        contexto["aviso_tracking"] = str(e)
    return render(request, "operador/pedido.html", contexto)


@gestion
@require_POST
def pedido_estado(request, pk):
    try:
        request.api.post(
            "pedidos",
            f"/api/pedidos/{pk}/cambiar-estado/",
            {
                "estado": request.POST.get("estado"),
                "comentario": request.POST.get("comentario", ""),
            },
        )
        messages.success(request, "Estado actualizado.")
    except ApiError as e:
        messages.error(request, str(e))
    return redirect("operador_pedido", pk=pk)


@gestion
@require_POST
def pedido_asignar(request, pk):
    try:
        request.api.patch(
            "pedidos",
            f"/api/pedidos/{pk}/",
            {"repartidor_id": request.POST.get("repartidor_id") or None},
        )
        messages.success(request, "Asignación guardada.")
    except ApiError as e:
        messages.error(request, str(e))
    return redirect("operador_pedido", pk=pk)


@gestion
def clientes(request):
    api = request.api
    elegido = request.GET.get("cliente", "")
    ficha = api.get("pedidos", f"/api/clientes/{int(elegido)}/") if elegido.isdecimal() else None
    accion = request.POST.get("accion")
    cliente_form = ClienteForm(request.POST if accion == "cliente" else None, initial=ficha)
    direccion_form = DireccionForm(request.POST if accion == "direccion" else None)
    activo = {"cliente": cliente_form, "direccion": direccion_form}.get(accion)
    if activo is not None and activo.is_valid():
        try:
            if accion == "cliente":
                datos = activo.cleaned_data
                if ficha:
                    api.patch("pedidos", f"/api/clientes/{ficha['id']}/", datos)
                else:
                    ficha = api.post("pedidos", "/api/clientes/", datos)
                messages.success(request, "Cliente guardado.")
            elif ficha:
                api.post("pedidos", "/api/direcciones/", {**activo.datos(), "cliente": ficha["id"]})
                messages.success(request, "Dirección guardada.")
            return redirect(f"{request.path}?cliente={ficha['id']}" if ficha else request.path)
        except ApiError as e:
            aplicar_errores(activo, e)
    filtros = {k: request.GET[k] for k in ("search", "page") if request.GET.get(k)}
    datos = api.get("pedidos", "/api/clientes/", **filtros)
    return render(
        request,
        "operador/clientes.html",
        {
            "pagina": pagina(request, datos),
            "ficha": ficha,
            "cliente_form": cliente_form,
            "direccion_form": direccion_form,
        },
    )


@gestion
def flota(request):
    api = request.api
    nombres = repartidores(api)
    posiciones = api.get("tracking", "/api/ubicaciones/ultimas/")
    en_ruta = api.todos("pedidos", "/api/pedidos/", estado="en_ruta")
    sin_asignar = api.todos("pedidos", "/api/pedidos/", estado="creado", sin_repartidor="true")
    incidencias = api.todos("pedidos", "/api/pedidos/", estado="incidencia")
    ocupados = {p["repartidor_id"] for p in en_ruta if p["repartidor_id"]}
    limite = timezone.now() - SIN_SENAL
    recientes = {u["repartidor_id"] for u in posiciones if parse_datetime(u["timestamp"]) >= limite}
    zonas = {}
    for p in sin_asignar:
        d = p["destino_detalle"]
        zona = zonas.setdefault((d["ciudad"], d["colonia"]), {"pedidos": [], "peso": 0.0})
        zona["pedidos"].append(p)
        zona["peso"] += float(p["peso_kg"])
    return render(
        request,
        "operador/flota.html",
        {
            "posiciones": posiciones,
            "repartidores": nombres,
            "sin_asignar": sin_asignar,
            "incidencias": incidencias,
            "sin_senal": [nombres.get(i, f"Usuario #{i}") for i in sorted(ocupados - recientes)],
            "zonas": [{"ciudad": c, "colonia": col, **z} for (c, col), z in sorted(zonas.items())],
        },
    )


@gestion
def chats(request):
    api = request.api
    estado = request.GET.get("estado", "escalada")
    params = {"estado": estado}
    if request.GET.get("page"):
        params["page"] = request.GET["page"]
    datos = api.get("chatbot", "/api/conversaciones/", **params)
    elegido = request.GET.get("c", "")
    conversacion = None
    if elegido.isalnum():
        conversacion = api.get("chatbot", f"/api/conversaciones/{elegido}/")
    return render(
        request,
        "operador/chats.html",
        {"pagina": pagina(request, datos), "estado": estado, "conversacion": conversacion},
    )


@gestion
@require_POST
def chat_accion(request, cid, accion):
    if not cid.isalnum() or accion not in ("responder", "cerrar"):
        return redirect("operador_chats")
    datos = {"mensaje": request.POST.get("mensaje", "")} if accion == "responder" else None
    try:
        request.api.post("chatbot", f"/api/conversaciones/{cid}/{accion}/", datos)
    except ApiError as e:
        messages.error(request, str(e))
    estado = "cerrada" if accion == "cerrar" else "escalada"
    return redirect(f"/operador/conversaciones/?estado={estado}&c={cid}")
