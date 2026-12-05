import csv

from django.http import HttpResponse
from django.shortcuts import render

from ..dominio import ESTADOS
from ..formularios import FiltroReporteForm
from ..sesion import GESTION, requiere_rol
from .operador import repartidores

gerencia = requiere_rol(*GESTION)
REPORTES = {
    "desempeno": ("Desempeño de entregas", "Pedidos por estado, tasa de éxito y tiempo"),
    "repartidor": ("Por repartidor", "Pedidos de cada repartidor por estado"),
    "asistente": ("Atención del asistente", "Conversaciones abiertas, escaladas y cerradas"),
}


def _conversaciones(api, **params):
    return api.get("chatbot", "/api/conversaciones/", page_size=1, **params)["count"]


def _barras(filas):
    mayor = max((f["total"] for f in filas), default=0)
    return [{**f, "ancho": round(100 * f["total"] / mayor)} for f in filas] if mayor else []


@gerencia
def indicadores(request):
    api = request.api
    m = api.get("pedidos", "/api/pedidos/metricas/")
    nombres = repartidores(api)
    por_repartidor = [
        {"etiqueta": nombres.get(r["repartidor_id"], f"#{r['repartidor_id']}"), **r}
        for r in m["por_repartidor"]
    ]
    total_chats = _conversaciones(api)
    escaladas = _conversaciones(api, estado="escalada")
    return render(
        request,
        "gerente/indicadores.html",
        {
            "m": m,
            "escaladas": escaladas,
            "total_chats": total_chats,
            "por_repartidor": _barras(por_repartidor),
            "por_ciudad": _barras([{"etiqueta": c["ciudad"], **c} for c in m["por_ciudad"]]),
        },
    )


def _tabla(api, reporte, params):
    if reporte == "asistente":
        fechas = {k: v for k, v in params.items() if k != "ciudad"}
        filas = [
            [nombre, _conversaciones(api, estado=clave, **fechas)]
            for clave, nombre in (
                ("abierta", "Abiertas"),
                ("escalada", "Escaladas"),
                ("cerrada", "Cerradas"),
            )
        ]
        return ["Estado", "Conversaciones"], [*filas, ["Total", _conversaciones(api, **fechas)]]
    m = api.get("pedidos", "/api/pedidos/metricas/", **params)
    if reporte == "repartidor":
        nombres = repartidores(api)
        return ["Repartidor", *ESTADOS.values(), "Total"], [
            [
                nombres.get(r["repartidor_id"], f"#{r['repartidor_id']}"),
                *(r["por_estado"].get(e, 0) for e in ESTADOS),
                r["total"],
            ]
            for r in m["por_repartidor"]
        ]
    filas = [[nombre, m["por_estado"][clave]] for clave, nombre in ESTADOS.items()]
    filas += [
        ["Total", m["total"]],
        ["Tasa de éxito (%)", m["tasa_exito"] if m["tasa_exito"] is not None else "—"],
        [
            "Horas promedio de entrega",
            m["horas_promedio_entrega"] if m["horas_promedio_entrega"] is not None else "—",
        ],
    ]
    return ["Indicador", "Valor"], filas


def celda_segura(valor):
    """Evita que una hoja de cálculo interprete un texto como fórmula."""
    if isinstance(valor, str) and valor.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + valor
    return valor


@gerencia
def reportes(request):
    form = FiltroReporteForm(request.GET or None)
    elegido = request.GET.get("reporte")
    contexto = {"form": form, "reportes": REPORTES, "elegido": REPORTES.get(elegido)}
    if elegido in REPORTES and (not request.GET or not form.errors):
        columnas, filas = _tabla(request.api, elegido, form.params())
        if request.GET.get("formato") == "csv":
            respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
            respuesta["Content-Disposition"] = f'attachment; filename="{elegido}.csv"'
            respuesta.write("﻿")  # para que Excel reconozca UTF-8
            escritor = csv.writer(respuesta)
            escritor.writerow(columnas)
            escritor.writerows([celda_segura(c) for c in fila] for fila in filas)
            return respuesta
        contexto |= {"columnas": columnas, "filas": filas}
    return render(request, "gerente/reportes.html", contexto)
