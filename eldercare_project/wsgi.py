"""
WSGI config for eldercare_project project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'eldercare_project.settings')

application = get_wsgi_application()

# Start after fork on the first request in each web worker. Device row locks
# and last_tick protect overlapping workers and scheduled checks.
if os.environ.get("RENDER") == "true":
    import threading
    from accounts.push import check_while_awake

    django_app = application
    start_lock = threading.Lock()
    checker = None

    def application(environ, start_response):
        global checker
        if checker is None or not checker.is_alive():
            with start_lock:
                if checker is None or not checker.is_alive():
                    checker = threading.Thread(target=check_while_awake, daemon=True, name="care-reminders")
                    checker.start()
        return django_app(environ, start_response)
