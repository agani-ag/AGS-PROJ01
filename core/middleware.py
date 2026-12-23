"""Maintenance mode: when switched on in /admin, every page shows the
"Under Maintenance" screen. The owner's /admin session is let through."""
from django.shortcuts import render

from .models import SiteSettings

EXEMPT = ("/admin", "/static/", "/sw.js", "/favicon")


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if (not path.startswith(EXEMPT)
                and not request.session.get("owner_admin")
                and SiteSettings.get().maintenance):
            resp = render(request, "maintenance.html", status=503)
            resp["Retry-After"] = "120"
            resp["Cache-Control"] = "no-store"
            return resp
        return self.get_response(request)
