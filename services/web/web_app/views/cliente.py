from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..api import ApiError
from ..dominio import texto_direccion
from ..formularios import DireccionForm, EnvioForm, FichaForm, aplicar_errores
from ..sesion import requiere_rol
from .comun import pagina

solo_cliente = requiere_rol("cliente")
TITULOS_AVISO = {
    "en_ruta": "Tu paquete va en ruta",
    "entregado": "Paquete entregado",
    "incidencia": "Incidencia en la entrega",
    "devuelto": "Paquete devuelto",
}


def _ficha(request):
    return request.api.opcional("pedidos", "/api/clientes/me/")


def _sin_ficha(request, form=None):
    u = request.usuario
    inicial = {
        "nombre": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
        "telefono": u.get("telefono", ""),
    }
    return render(
        request, "cliente/sin_vincular.html", {"form": form or FichaForm(initial=inicial)}
    )


@solo_cliente
def pedidos(request):
    if not _ficha(request):
        return _sin_ficha(request)
    params = {"page": request.GET["page"]} if request.GET.get("page") else {}
    datos = request.api.get("pedidos", "/api/pedidos/", **params)
    return render(request, "cliente/pedidos.html", {"pagina": pagina(request, datos)})


@solo_cliente
@require_POST
def ficha(request):
    form = FichaForm(request.POST)
    if form.is_valid():
        try:
            request.api.post("pedidos", "/api/clientes/me/", form.cleaned_data)
            return redirect("cliente_pedidos")
        except ApiError as e:
            aplicar_errores(form, e)
    return _sin_ficha(request, form)


@solo_cliente
def pedido(request, pk):
    datos = request.api.get("pedidos", f"/api/pedidos/{pk}/")
    return render(
        request,
        "cliente/pedido.html",
        {"pedido": datos, "historial": request.api.get("pedidos", f"/api/pedidos/{pk}/historial/")},
    )


@solo_cliente
def nuevo(request):
    datos_ficha = _ficha(request)
    if not datos_ficha:
        return _sin_ficha(request)
    propias = [(d["id"], texto_direccion(d)) for d in datos_ficha["direcciones"]]
    accion = request.POST.get("accion")
    envio = EnvioForm(
        request.POST if accion == "envio" else None, origenes=propias, destinos=propias
    )
    direccion = DireccionForm(request.POST if accion == "direccion" else None, prefix="dir")
    # La persona cliente no captura coordenadas.
    del direccion.fields["latitud"], direccion.fields["longitud"]
    if accion == "direccion" and direccion.is_valid():
        try:
            request.api.post("pedidos", "/api/direcciones/", direccion.cleaned_data)
            messages.success(request, "Dirección guardada.")
            return redirect("cliente_nuevo")
        except ApiError as e:
            aplicar_errores(direccion, e)
    if accion == "envio" and envio.is_valid():
        try:
            creado = request.api.post("pedidos", "/api/pedidos/", envio.datos())
            messages.success(request, "Envío solicitado.")
            return redirect("cliente_pedido", pk=creado["id"])
        except ApiError as e:
            aplicar_errores(envio, e)
    return render(
        request,
        "cliente/nuevo.html",
        {"form": envio, "direccion_form": direccion, "direcciones": propias},
    )


@solo_cliente
def chat(request):
    api = request.api
    texto = ""
    if request.method == "POST":
        if request.POST.get("accion") == "nueva":
            request.session["chat"] = "nueva"
            return redirect("cliente_chat")
        texto = request.POST.get("mensaje", "").strip()
        if texto:
            datos = {"mensaje": texto}
            if request.session.get("chat") not in (None, "nueva"):
                datos["conversation_id"] = request.session["chat"]
            try:
                salida = api.post("chatbot", "/api/chat/", datos, timeout=settings.CHAT_TIMEOUT)
                request.session["chat"] = salida["conversation_id"]
                return redirect("cliente_chat")
            except ApiError as e:
                messages.error(request, str(e))
    actual = request.session.get("chat")
    conversacion = None
    if actual is None:  # al volver a entrar se retoma la última conversación abierta
        recientes = api.get("chatbot", "/api/conversaciones/")["results"]
        conversacion = next((c for c in recientes if c["estado"] != "cerrada"), None)
        if conversacion:
            request.session["chat"] = conversacion["id"]
    elif actual != "nueva":
        conversacion = api.opcional("chatbot", f"/api/conversaciones/{actual}/")
    return render(request, "cliente/chat.html", {"conversacion": conversacion, "texto": texto})


@solo_cliente
def avisos(request):
    cambios = request.api.get("pedidos", "/api/pedidos/avisos/")
    for aviso in cambios:
        aviso["titulo"] = TITULOS_AVISO.get(aviso["estado_nuevo"], "Cambio en tu pedido")
    return render(request, "cliente/avisos.html", {"avisos": cambios})
