import math


def pagina(request, datos):
    """Normaliza los dos formatos de paginación de las APIs."""
    actual = request.GET.get("page", "1")
    actual = int(actual) if actual.isdigit() else 1
    tamano = datos.get("page_size", 20)
    total = max(1, math.ceil(datos["count"] / tamano))
    return {
        "resultados": datos["results"],
        "total": datos["count"],
        "actual": actual,
        "paginas": total,
        "anterior": actual - 1 if actual > 1 else None,
        "siguiente": actual + 1 if actual < total else None,
    }
