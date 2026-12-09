import re
from urllib.parse import urlencode

from django import template
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.formats import date_format
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe
from django.utils.timesince import timesince

from .. import dominio, sesion

register = template.Library()


@register.filter
def fecha(valor):
    momento = parse_datetime(valor) if isinstance(valor, str) else valor
    if not momento:
        return "—"
    return date_format(timezone.localtime(momento), "d M Y, H:i")


@register.filter
def iniciales(valor):
    partes = str(valor or "").split()
    return "".join(p[0] for p in partes[:2]).upper()


@register.filter
def mensaje(texto):
    """El asistente responde con marcas de Markdown: se escapan los datos y solo se dan negritas."""
    seguro = escape(texto or "").replace("`", "")
    return mark_safe(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", seguro))


@register.filter
def hace(valor):
    momento = parse_datetime(valor) if isinstance(valor, str) else valor
    return f"hace {timesince(momento, depth=1)}" if momento else ""


@register.filter
def estado(valor):
    return dominio.ESTADOS.get(valor, (valor or "").capitalize())


@register.filter
def rol(valor):
    return sesion.NOMBRE_ROL.get(valor, valor)


@register.filter
def prioridad(valor):
    return dominio.PRIORIDADES.get(valor, (valor or "").capitalize())


@register.filter
def dinero(valor):
    try:
        return f"${float(valor):,.2f}"
    except (TypeError, ValueError):
        return "—"


@register.filter
def legible(valor):
    return str(valor or "").replace("_", " ").capitalize()


@register.filter
def direccion(valor):
    return dominio.texto_direccion(valor) if valor else "—"


@register.filter
def clave(diccionario, k):
    return diccionario.get(k)


@register.filter
def mapa(punto):
    """Enlace a OpenStreetMap; las coordenadas solo salen si la persona lo abre."""
    if punto and punto.get("latitud") is not None:
        lat, lon = punto["latitud"], punto["longitud"]
        return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}"
    if punto and punto.get("calle"):
        consulta = urlencode({"query": dominio.texto_direccion(punto)})
        return f"https://www.openstreetmap.org/search?{consulta}"
    return ""


@register.simple_tag(takes_context=True)
def url_con(context, **cambios):
    """Query string actual con los parámetros indicados reemplazados."""
    params = context["request"].GET.copy()
    for k, v in cambios.items():
        if v in (None, ""):
            params.pop(k, None)
        else:
            params[k] = v
    return "?" + params.urlencode()


@register.simple_tag
def icono(nombre):
    """Icono del sprite de base.html; decorativo, el texto va aparte."""
    return format_html(
        '<svg class="icono" aria-hidden="true"><use href="#i-{}"></use></svg>', nombre
    )
