import csv
import math
from datetime import timedelta

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.formats import date_format

from ..dominio import ESTADOS
from ..formularios import FiltroReporteForm
from ..sesion import GESTION, requiere_rol
from .operador import repartidores

gerencia = requiere_rol(*GESTION)
DIAS, ALTO = 30, 10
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


def _comparar(titulo, ahora, antes, subir_es_bueno=True):
    delta = ahora - antes
    bueno = delta >= 0 if subir_es_bueno else delta <= 0
    return {
        "titulo": titulo,
        "ahora": ahora,
        "antes": antes,
        "delta": f"{delta:+d}",
        "bueno": bueno,
    }


def grafica_diaria(por_dia, hoy):
    """Columnas de puntos para los últimos días; cada punto vale lo necesario para caber en 10."""
    datos = {d["fecha"]: d for d in por_dia}
    mayor = max((d["total"] for d in por_dia), default=0)
    por_punto = max(1, math.ceil(mayor / ALTO))
    columnas = []
    for atras in range(DIAS - 1, -1, -1):
        dia = hoy - timedelta(days=atras)
        d = datos.get(str(dia), {"total": 0, "entregados": 0})
        puntos = math.ceil(d["total"] / por_punto)
        llenos = math.ceil(d["entregados"] / por_punto)
        columnas.append(
            {
                "etiqueta": date_format(dia, "d M"),
                "total": d["total"],
                "entregados": d["entregados"],
                "pico": mayor > 0 and d["total"] == mayor,
                "puntos": ["lleno"] * llenos + [""] * (puntos - llenos) or ["base"],
            }
        )
    return columnas, por_punto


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
    hoy = timezone.localdate()
    corte = hoy - timedelta(days=DIAS - 1)
    actual = api.get("pedidos", "/api/pedidos/metricas/", desde=str(corte), hasta=str(hoy))
    previo = api.get(
        "pedidos",
        "/api/pedidos/metricas/",
        desde=str(corte - timedelta(days=DIAS)),
        hasta=str(corte - timedelta(days=1)),
    )
    dias, por_punto = grafica_diaria(actual["por_dia"], hoy)
    exito = round((m["tasa_exito"] or 0) / 5)
    return render(
        request,
        "gerente/indicadores.html",
        {
            "m": m,
            "dias": dias,
            "por_punto": por_punto,
            "medidor": [i < exito for i in range(20)],
            "comparados": [
                _comparar("Pedidos", actual["total"], previo["total"]),
                _comparar(
                    "Entregados",
                    actual["por_estado"]["entregado"],
                    previo["por_estado"]["entregado"],
                ),
                _comparar(
                    "Incidencias",
                    actual["por_estado"]["incidencia"],
                    previo["por_estado"]["incidencia"],
                    subir_es_bueno=False,
                ),
            ],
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
    if elegido in REPORTES and not form.errors:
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
