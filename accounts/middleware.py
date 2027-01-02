"""Small security middlewares for Medigurdian."""

from __future__ import annotations

from django.conf import settings
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin


class SecurityHeadersMiddleware(MiddlewareMixin):
    """Adds a Content-Security-Policy and a few hardening headers.

    The policy allows the locally vendored Bootstrap/Chart.js assets and the
    inline styles/scripts that the existing templates use.  It is deliberately
    strict about what may be *framed* (nothing) and where forms may post.
    """

    # Inline styles/scripts are used extensively by the existing templates,
    # so 'unsafe-inline' is required; no external script host is allowed.
    CSP = (
        "default-src 'self'; "
        "img-src 'self' data: blob:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "object-src 'none'"
    )

    def process_request(self, request):
        # Render replaces Host. Use the configured, allowlisted frontend only
        # for Google routes marked by our Vercel rewrite, including token exchange.
        if (
            request.path_info.startswith("/accounts/google/")
            and request.GET.get("_via") == "vercel"
            and settings.SITE_DOMAIN in settings.ALLOWED_HOSTS
            and settings.SITE_DOMAIN.endswith(".vercel.app")
        ):
            request.META["HTTP_HOST"] = settings.SITE_DOMAIN

    def process_response(self, request, response):
        if settings.DEBUG and self._is_http_preview(request):
            # The sandbox preview is served over plain HTTP inside an iframe:
            # upgrade-insecure-requests / frame-ancestors 'none' would break it.
            return response
        response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        response.setdefault(
            "Permissions-Policy", "geolocation=(self), camera=(), microphone=()"
        )
        return response

    @staticmethod
    def _is_http_preview(request):
        host = request.get_host()
        return host.endswith(".e2b.app") or host.startswith("localhost") or host.startswith(
            "127.0.0.1"
        )


class NoCacheForAuthenticatedMiddleware(MiddlewareMixin):
    """Prevent browsers caching authenticated health pages."""

    SENSITIVE_PREFIXES = ("/dashboard", "/medicine", "/health", "/emergency", "/care/", "/profile",
                          "/accounts/", "/android/", "/logout", "/notifications", "/api/", "/reminder")

    def process_response(self, request, response):
        path = request.path
        if getattr(request, "user", None) is not None and request.user.is_authenticated:
            # Refresh at most once per day on page visits, never from background
            # push requests. Leave deliberately short or browser-only sessions alone.
            if (request.method == "GET" and response.status_code == 200
                    and response.get("Content-Type", "").startswith("text/html")
                    and request.session.get("_session_expiry") in (None, settings.SESSION_COOKIE_AGE)):
                today = timezone.now().date().isoformat()
                if request.session.get("_last_page_visit") != today:
                    request.session["_last_page_visit"] = today
        if not path.startswith(("/android/releases/", "/static/")) and (
            path.startswith(self.SENSITIVE_PREFIXES) or getattr(getattr(request, "user", None), "is_authenticated", False)
        ):
            from django.utils.cache import add_never_cache_headers
            add_never_cache_headers(response)
            response["Pragma"] = "no-cache"
            response["X-Robots-Tag"] = "noindex, noarchive"
        return response
