"""Reglas de presentación compartidas por las vistas."""

import math

ESTADOS = {
    "creado": "Creado",
    "en_ruta": "En ruta",
    "entregado": "Entregado",
    "incidencia": "Incidencia",
    "devuelto": "Devuelto",
}
# Espejo de Pedido.TRANSICIONES: solo decide qué botones mostrar; pedidos valida.
TRANSICIONES = {
    "creado": ["en_ruta"],
    "en_ruta": ["entregado", "incidencia"],
    "incidencia": ["en_ruta", "devuelto"],
}
PRIORIDADES = {"urgente": "Urgente", "alta": "Alta", "normal": "Normal", "baja": "Baja"}
ORDEN_PRIORIDAD = {"urgente": 0, "alta": 1, "normal": 2, "baja": 3}


def nombre_usuario(u):
    return f"{u.get('first_name', '')} {u.get('last_name', '')}".strip() or u["email"]


def texto_direccion(d):
    return f"{d['calle']} {d['numero']}, {d['colonia']}, {d['ciudad']}"


def _coords(pedido):
    d = pedido["destino_detalle"]
    if d.get("latitud") is None or d.get("longitud") is None:
        return None
    return float(d["latitud"]), float(d["longitud"])


def _distancia(a, b):
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


def ordenar_ruta(pedidos):
    """Orden sugerido: por prioridad; dentro de ella, vecino más cercano y luego por colonia.

    shortcut: heurística voraz sin capacidad ni calles; OR-Tools cuando exista el servicio de ruteo.
    """
    ruta, actual = [], None
    for nivel in sorted({ORDEN_PRIORIDAD.get(p["prioridad"], 2) for p in pedidos}):
        grupo = [p for p in pedidos if ORDEN_PRIORIDAD.get(p["prioridad"], 2) == nivel]
        con = [p for p in grupo if _coords(p)]
        while con:
            sig = min(con, key=lambda p: _distancia(actual, _coords(p))) if actual else con[0]
            con.remove(sig)
            ruta.append(sig)
            actual = _coords(sig)
        sin = [p for p in grupo if not _coords(p)]
        ruta += sorted(
            sin, key=lambda p: (p["destino_detalle"]["ciudad"], p["destino_detalle"]["colonia"])
        )
    return ruta
