"""Configuración del servicio web (vistas HTML). Todo secreto viene del entorno."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-dev-only-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [
    h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h
]

INSTALLED_APPS = ["django.contrib.messages", "web_app"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "web_app.middleware.ErroresApiMiddleware",
]

ROOT_URLCONF = "web.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "web_app.sesion.contexto",
            ],
        },
    },
]

WSGI_APPLICATION = "web.wsgi.application"

# Sin base de datos: los datos son de los microservicios y la sesión va en una cookie firmada.
DATABASES = {}
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_AGE = 24 * 3600  # vida del refresh token
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = (
    os.environ.get("WEB_COOKIE_SECURE", "false").lower() == "true"
)
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"
# Detrás del HTTPS de Cloud Run la app recibe HTTP: sin esto, CSRF rechaza todo formulario.
# Solo se activa detrás de un proxy que fije X-Forwarded-Proto; en local se podría falsificar.
if os.environ.get("WEB_DETRAS_DE_PROXY", "false").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("WEB_CSRF_ORIGENES", "").split(",") if o]

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

AUTH_URL = os.environ.get("AUTH_URL", "http://localhost:8001")
PEDIDOS_URL = os.environ.get("PEDIDOS_URL", "http://localhost:8002")
TRACKING_URL = os.environ.get("TRACKING_URL", "http://localhost:8003")
CHATBOT_URL = os.environ.get("CHATBOT_URL", "http://localhost:8004")
SERVICE_TIMEOUT = 5
CHAT_TIMEOUT = 95  # varias rondas con el proveedor de IA; mayor al timeout de gunicorn del chatbot
