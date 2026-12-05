"""Indicadores de operación calculados al vuelo sobre los pedidos."""

from django.db.models import Count, Q
from django.db.models.functions import TruncDate

from .models import HistorialEstado, Pedido


def calcular(pedidos):
    pedidos = pedidos.order_by()
    por_estado = {estado: 0 for estado in Pedido.Estado.values}
    for fila in pedidos.values("estado").annotate(total=Count("id")):
        por_estado[fila["estado"]] = fila["total"]
    cerrados = por_estado["entregado"] + por_estado["devuelto"]

    entregas = HistorialEstado.objects.filter(
        pedido__in=pedidos, estado_nuevo=Pedido.Estado.ENTREGADO
    ).values_list("fecha", "pedido__creado")
    horas = [(fecha - creado).total_seconds() / 3600 for fecha, creado in entregas]

    repartidores = {}
    filas = pedidos.exclude(repartidor_id=None).values("repartidor_id", "estado")
    for fila in filas.annotate(total=Count("id")):
        datos = repartidores.setdefault(
            fila["repartidor_id"],
            {"repartidor_id": fila["repartidor_id"], "total": 0, "por_estado": {}},
        )
        datos["por_estado"][fila["estado"]] = fila["total"]
        datos["total"] += fila["total"]

    por_dia = pedidos.annotate(dia=TruncDate("creado")).values("dia")
    por_dia = por_dia.annotate(
        total=Count("id"), entregados=Count("id", filter=Q(estado=Pedido.Estado.ENTREGADO))
    ).order_by("dia")

    ciudades = pedidos.values("direccion_destino__ciudad").annotate(total=Count("id"))
    return {
        "total": sum(por_estado.values()),
        "sin_repartidor": pedidos.filter(repartidor_id=None).count(),
        "por_estado": por_estado,
        "tasa_exito": round(100 * por_estado["entregado"] / cerrados, 1) if cerrados else None,
        "horas_promedio_entrega": round(sum(horas) / len(horas), 1) if horas else None,
        "por_repartidor": sorted(repartidores.values(), key=lambda r: -r["total"]),
        "por_dia": [
            {"fecha": str(d["dia"]), "total": d["total"], "entregados": d["entregados"]}
            for d in por_dia
        ],
        "por_ciudad": [
            {"ciudad": f["direccion_destino__ciudad"], "total": f["total"]}
            for f in ciudades.order_by("-total", "direccion_destino__ciudad")
        ],
    }
