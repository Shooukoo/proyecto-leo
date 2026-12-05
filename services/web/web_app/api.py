"""Único punto de salida HTTP hacia los microservicios, con el token de la sesión."""

import base64
import json

import requests
from django.conf import settings

# shortcut: tope de 20 páginas de 100 en `todos`; paginar en pantalla si se supera.
MAX_PAGINAS = 20


class ApiError(Exception):
    def __init__(self, status, data=None):
        super().__init__(f"{status}: {data}")
        self.status, self.data = status, data

    def errores(self):
        """Lista de (campo o None, mensaje) a partir del formato de errores de DRF."""
        if isinstance(self.data, dict):
            pares = []
            for campo, valor in self.data.items():
                general = campo in ("detail", "non_field_errors")
                for msg in valor if isinstance(valor, list) else [valor]:
                    pares.append((None if general else campo, str(msg)))
            return pares
        if isinstance(self.data, list):
            return [(None, str(m)) for m in self.data]
        return [(None, str(self.data or "El servicio respondió con un error."))]

    def __str__(self):
        return " ".join(f"{c}: {m}" if c else m for c, m in self.errores())


class SesionExpirada(Exception):
    pass


def claims(token):
    """Lee los claims sin verificar: la firma la comprueban las APIs en cada llamada."""
    cuerpo = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))


class Api:
    def __init__(self, request):
        self.request = request

    def llamar(self, servicio, metodo, ruta, *, auth=True, timeout=None, **kwargs):
        resp = self._enviar(servicio, metodo, ruta, auth, timeout, kwargs)
        if resp.status_code == 401 and auth:
            self._refrescar()
            resp = self._enviar(servicio, metodo, ruta, auth, timeout, kwargs)
            if resp.status_code == 401:
                raise SesionExpirada
        if resp.status_code == 204:
            return None
        try:
            data = resp.json()
        except ValueError:
            data = None
        if not resp.ok:
            if resp.status_code == 429:
                data = {"detail": "Demasiados intentos. Espera un minuto."}
            raise ApiError(resp.status_code, data)
        return data

    def get(self, servicio, ruta, **params):
        return self.llamar(servicio, "GET", ruta, params=params)

    def post(self, servicio, ruta, datos=None, **kwargs):
        return self.llamar(servicio, "POST", ruta, json=datos, **kwargs)

    def patch(self, servicio, ruta, datos):
        return self.llamar(servicio, "PATCH", ruta, json=datos)

    def opcional(self, servicio, ruta, **params):
        """Como get, pero un 404 devuelve None."""
        try:
            return self.get(servicio, ruta, **params)
        except ApiError as e:
            if e.status == 404:
                return None
            raise

    def todos(self, servicio, ruta, **params):
        resultados = []
        for pagina in range(1, MAX_PAGINAS + 1):
            data = self.get(servicio, ruta, **params, page=pagina, page_size=100)
            resultados += data["results"]
            if not data["results"] or len(resultados) >= data["count"]:
                break
        return resultados

    def _enviar(self, servicio, metodo, ruta, auth, timeout, kwargs):
        base = getattr(settings, f"{servicio.upper()}_URL")
        # auth limita intentos por IP: sin esto todos los usuarios compartirían la de la web.
        headers = {"X-Forwarded-For": self.request.META.get("REMOTE_ADDR", "")}
        if auth:
            headers["Authorization"] = f"Bearer {self.request.session.get('access', '')}"
        try:
            return requests.request(
                metodo,
                base + ruta,
                headers=headers,
                timeout=timeout or settings.SERVICE_TIMEOUT,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise ApiError(503, {"detail": f"El servicio {servicio} no está disponible."}) from exc

    def _refrescar(self):
        # shortcut: dos peticiones simultáneas con el mismo refresh mandan a login a una de ellas.
        sesion = self.request.session
        if not sesion.get("refresh"):
            raise SesionExpirada
        try:
            data = self.llamar(
                "auth",
                "POST",
                "/api/auth/refresh/",
                auth=False,
                json={"refresh": sesion["refresh"]},
            )
        except ApiError as e:
            if e.status in (400, 401):
                raise SesionExpirada from None
            raise
        sesion["access"], sesion["refresh"] = data["access"], data["refresh"]
        sesion["usuario"] = {**sesion["usuario"], "rol": claims(data["access"])["role"]}
