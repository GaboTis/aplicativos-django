from django.http import JsonResponse


def healthz(request):
    """Healthcheck para Coolify."""
    return JsonResponse({"status": "ok"})
