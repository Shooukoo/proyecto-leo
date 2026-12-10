#!/usr/bin/env python3
"""Recorre las pantallas de cada rol contra el stack real.

Uso: scripts/humo_web.py <DEMO_PASSWORD> [URL]   (por omisión, http://localhost:8000)
"""

import re
import sys
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

BASE = sys.argv[2].rstrip("/") if len(sys.argv) > 2 else "http://localhost:8000"
PANTALLAS = {
    "cliente": [
        "/cliente/",
        "/cliente/nuevo/",
        "/cliente/direcciones/",
        "/cliente/direcciones/nueva/",
        "/cliente/chat/",
        "/cliente/avisos/",
        "/cuenta/",
    ],
    "repartidor": ["/repartidor/", "/repartidor/historial/", "/cuenta/"],
    "operador": [
        "/operador/",
        "/operador/pedidos/",
        "/operador/pedidos/nuevo/",
        "/operador/por-asignar/",
        "/operador/flota/",
        "/operador/clientes/",
        "/operador/clientes/nuevo/",
        "/operador/conversaciones/",
    ],
    "gerente": ["/gerente/", "/gerente/reportes/?reporte=desempeno"],
    "admin": [
        "/admin-sistema/usuarios/",
        "/admin-sistema/usuarios/nuevo/",
        "/admin-sistema/servicios/",
    ],
}


def main(password):
    for usuario, rutas in PANTALLAS.items():
        navegador = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        # Por HTTPS, CSRF exige Origin o Referer, como los manda un navegador.
        navegador.addheaders = [("Origin", BASE), ("Referer", f"{BASE}/entrar/")]
        html = navegador.open(f"{BASE}/entrar/").read().decode()
        csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html).group(1)
        datos = {"csrfmiddlewaretoken": csrf, "email": f"{usuario}@paqueteria.test"}
        datos["password"] = password
        resp = navegador.open(f"{BASE}/entrar/", urllib.parse.urlencode(datos).encode())
        assert "/entrar/" not in resp.url, f"{usuario}: no pudo iniciar sesión"
        for ruta in rutas:
            resp = navegador.open(BASE + ruta)  # un 4xx o 5xx lanza excepción
            assert "/entrar/" not in resp.url, f"{usuario}: sesión perdida en {ruta}"
            print(f"ok {usuario} {ruta}")


if __name__ == "__main__":
    main(sys.argv[1])
