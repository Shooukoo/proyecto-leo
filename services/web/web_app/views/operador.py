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


def _sin_senal(api, nombres, en_ruta):
    """Repartidores con pedidos en ruta que no reportan posición hace más de 30 minutos."""
    posiciones = api.get("tracking", "/api/ubicaciones/ultimas/")
    ocupados = {p["repartidor_id"] for p in en_ruta if p["repartidor_id"]}
    limite = timezone.now() - SIN_SENAL
    recientes = {u["repartidor_id"] for u in posiciones if parse_datetime(u["timestamp"]) >= limite}
    return posiciones, [nombres.get(i, f"Usuario #{i}") for i in sorted(ocupados - recientes)]


@gestion
def resumen(request):
    api = request.api
    conteo = api.get("pedidos", "/api/pedidos/metricas/")
    nombres = repartidores(api)
    en_ruta = api.todos("pedidos", "/api/pedidos/", estado="en_ruta")
    por_asignar = api.get(
        "pedidos", "/api/pedidos/", estado="creado", sin_repartidor="true", page_size=1
    )
    avisos = []
    try:  # el resumen es la pantalla de inicio: un servicio caído no debe impedir verla
        _, sin_senal = _sin_senal(api, nombres, en_ruta)
    except ApiError as e:
        sin_senal, avisos = [], [str(e)]
    try:
        escaladas = api.get("chatbot", "/api/conversaciones/", estado="escalada", page_size=1)
        escaladas = escaladas["count"]
    except ApiError as e:
        escaladas, avisos = None, [*avisos, str(e)]
    return render(
        request,
        "operador/resumen.html",
        {
            "total": conteo["total"],
            "estados": [
                {"clave": k, "texto": v, "total": conteo["por_estado"][k]}
                for k, v in ESTADOS.items()
            ],
            "por_asignar": por_asignar["count"],
            "en_ruta": len(en_ruta),
            "repartidores_activos": len(
                {p["repartidor_id"] for p in en_ruta if p["repartidor_id"]}
            ),
            "incidencias": api.todos("pedidos", "/api/pedidos/", estado="incidencia"),
            "nombres": nombres,
            "sin_senal": sin_senal,
            "escaladas": escaladas,
            "avisos": avisos,
        },
    )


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
        messages.success(request, f"Asignación del pedido #{pk} guardada.")
    except ApiError as e:
        messages.error(request, str(e))
    if request.POST.get("volver") == "por_asignar":
        return redirect("operador_por_asignar")
    return redirect("operador_pedido", pk=pk)


@gestion
def clientes(request):
    filtros = {k: request.GET[k] for k in ("search", "page") if request.GET.get(k)}
    datos = request.api.get("pedidos", "/api/clientes/", **filtros)
    return render(request, "operador/clientes.html", {"pagina": pagina(request, datos)})


@gestion
def cliente(request, pk):
    api = request.api
    ficha = api.get("pedidos", f"/api/clientes/{pk}/")
    envios = api.get("pedidos", "/api/pedidos/", cliente=pk)
    return render(
        request,
        "operador/cliente.html",
        {"ficha": ficha, "envios": envios["results"], "total_envios": envios["count"]},
    )


@gestion
def cliente_form(request, pk=None):
    api = request.api
    ficha = api.get("pedidos", f"/api/clientes/{pk}/") if pk else None
    form = ClienteForm(request.POST or None, initial=ficha)
    if form.is_valid():
        try:
            if ficha:
                api.patch("pedidos", f"/api/clientes/{pk}/", form.cleaned_data)
            else:
                pk = api.post("pedidos", "/api/clientes/", form.cleaned_data)["id"]
            messages.success(request, "Cliente guardado.")
            return redirect("operador_cliente", pk=pk)
        except ApiError as e:
            aplicar_errores(form, e)
    return render(request, "operador/cliente_form.html", {"form": form, "ficha": ficha})


@gestion
def direccion_form(request, cliente=None, pk=None):
    """Alta (bajo un cliente) y edición de una dirección."""
    api = request.api
    actual = api.get("pedidos", f"/api/direcciones/{pk}/") if pk else None
    cliente = actual["cliente"] if actual else cliente
    ficha = api.get("pedidos", f"/api/clientes/{cliente}/")
    form = DireccionForm(request.POST or None, initial=actual)
    if form.is_valid():
        try:
            if actual:
                api.patch("pedidos", f"/api/direcciones/{pk}/", form.datos())
            else:
                api.post("pedidos", "/api/direcciones/", {**form.datos(), "cliente": cliente})
            messages.success(request, "Dirección guardada.")
            return redirect("operador_cliente", pk=cliente)
        except ApiError as e:
            aplicar_errores(form, e)
    return render(
        request,
        "operador/direccion_form.html",
        {"form": form, "ficha": ficha, "direccion": actual},
    )


@gestion
def flota(request):
    api = request.api
    nombres = repartidores(api)
    en_ruta = api.todos("pedidos", "/api/pedidos/", estado="en_ruta")
    posiciones, sin_senal = _sin_senal(api, nombres, en_ruta)
    carga = {}
    for p in en_ruta:
        carga[p["repartidor_id"]] = carga.get(p["repartidor_id"], 0) + 1
    con_posicion = {u["repartidor_id"] for u in posiciones}
    return render(
        request,
        "operador/flota.html",
        {
            "posiciones": posiciones,
            "repartidores": nombres,
            "carga": carga,
            "sin_senal": sin_senal,
            "sin_reportar": [n for i, n in nombres.items() if i not in con_posicion],
        },
    )


@gestion
def por_asignar(request):
    api = request.api
    sin_asignar = api.todos("pedidos", "/api/pedidos/", estado="creado", sin_repartidor="true")
    zonas = {}
    for p in sin_asignar:
        d = p["destino_detalle"]
        zona = zonas.setdefault((d["ciudad"], d["colonia"]), {"pedidos": [], "peso": 0.0})
        zona["pedidos"].append(p)
        zona["peso"] += float(p["peso_kg"])
    return render(
        request,
        "operador/por_asignar.html",
        {
            "total": len(sin_asignar),
            "repartidores": repartidores(api),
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
