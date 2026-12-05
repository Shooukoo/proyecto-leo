from django.http import JsonResponse
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok", "service": "web"})


urlpatterns = [path("health/", health), path("", include("web_app.urls"))]
