"""Maintenance mode: when switched on in /admin, every page shows the
"Under Maintenance" screen to everyone, in the app and in any browser.
Only /admin itself stays open, so it can be switched off again."""
from django.shortcuts import render

from .models import SiteSettings

EXEMPT = ("/admin", "/static/", "/sw.js", "/favicon", "/status.json")


class MaintenanceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if not path.startswith(EXEMPT) and SiteSettings.get().maintenance:
            resp = render(request, "maintenance.html", status=503)
            resp["Retry-After"] = "120"
            resp["Cache-Control"] = "no-store"
            return resp
        return self.get_response(request)


class LanguageMiddleware:
    """Tamil / English: rewrites finished HTML pages into Tamil when the
    visitor picked Tamil with the language button (see core/i18n.py)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from .i18n import COOKIE, translate_html
        request.LANG = "ta" if request.COOKIES.get(COOKIE) == "ta" else "en"
        response = self.get_response(request)
        if (request.LANG == "ta" and not response.streaming
                and not request.path.startswith("/admin")  # owner's page stays English
                and response.get("Content-Type", "").startswith("text/html")):
            charset = response.charset or "utf-8"
            response.content = translate_html(response.content.decode(charset)).encode(charset)
            if response.has_header("Content-Length"):
                response["Content-Length"] = str(len(response.content))
        if response.get("Content-Type", "").startswith("text/html"):
            response.setdefault("Vary", "Cookie")
        return response
