"""
Django settings for the Mediguardian elderly care platform.

Project layout: ``eldercare_project`` (project package) + ``accounts`` (main app).
All deployment-specific values are read from environment variables so the same
codebase runs locally (SQLite, DEBUG=True) and in production (PostgreSQL, DEBUG=False).

Environment variables
---------------------
SECRET_KEY              Django secret key (required in production)
DEBUG                   "True"/"False" (default: False — safe by default)
.env                    Loaded from the project root; OS environment variables take precedence
ALLOWED_HOSTS           Comma separated host list
CSRF_TRUSTED_ORIGINS    Comma separated origins, e.g. https://medigurdian.onrender.com
DATABASE_URL            postgres://... (falls back to local SQLite)
GOOGLE_CLIENT_ID        Google OAuth 2.0 client id
GOOGLE_CLIENT_SECRET    Google OAuth 2.0 client secret
SITE_DOMAIN             Hostname used for django.contrib.sites (e.g. medigurdian.onrender.com)
SITE_NAME               Display name (default: Mediguardian)
GOOGLE_AUTH_ENABLED     "True" to expose the "Continue with Google" button
EMAIL_*                 SMTP configuration (console backend when unset)
SECURE_SSL_REDIRECT     "True" in production (default: not DEBUG)
TIME_ZONE               IANA timezone used for scheduling (default Asia/Kolkata)
"""

from pathlib import Path
import os

from decouple import Config, RepositoryEmpty, RepositoryEnv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / '.env'
ENV_REPOSITORY = (
    RepositoryEnv(str(ENV_FILE)) if ENV_FILE.is_file() else RepositoryEmpty()
)
ENV_CONFIG = Config(ENV_REPOSITORY)


# ---------------------------------------------------------------------------
# Environment helpers
# ---------------------------------------------------------------------------
def get_env(key, default=None, var_type=str):
    """Read an environment variable and cast it to the requested type."""
    value = ENV_CONFIG(key, default=default)
    if value is None:
        return None
    if var_type == bool:
        if isinstance(value, bool):
            return value
        normalized = str(value).strip().lower()
        if normalized in ('true', '1', 'yes', 'on'):
            return True
        if normalized in ('false', '0', 'no', 'off'):
            return False
        raise ValueError(
            f"Environment variable {key} must be a boolean "
            "(true/false, 1/0, yes/no, or on/off)."
        )
    if var_type == int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
    if var_type == list:
        return [item.strip() for item in str(value).split(',') if item.strip()]
    return value


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
# DEBUG defaults to False so a forgotten env var never exposes a debug page.
DEBUG = get_env('DEBUG', 'False', bool)

# In production SECRET_KEY must be provided. A deterministic local fallback keeps
# `manage.py runserver` working for contributors without any .env file.
ON_RENDER = os.environ.get("RENDER") == "true" or bool(os.environ.get("RENDER_SERVICE_ID"))
if ON_RENDER and not (get_env("SECRET_KEY") or "").strip():
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("Set SECRET_KEY on Render before starting the service.")

SECRET_KEY = get_env('SECRET_KEY') or (
    'django-insecure-local-development-only-key-change-me-0123456789abcdef'
)

ALLOWED_HOSTS = get_env(
    'ALLOWED_HOSTS',
    'localhost,127.0.0.1,testserver,.e2b.app',
    list,
)

CSRF_TRUSTED_ORIGINS = get_env('CSRF_TRUSTED_ORIGINS', '', list)

# Render / reverse-proxy support
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'django.contrib.sites',

    # Third party
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',

    # Local
    'accounts',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'accounts.interface.preferences',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'accounts.middleware.SecurityHeadersMiddleware',
    'accounts.middleware.NoCacheForAuthenticatedMiddleware',
]

ROOT_URLCONF = 'eldercare_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': False,
        'OPTIONS': {
            'loaders': [('accounts.interface.LanguageCache', [
                'accounts.interface.InterfaceLoader', 'django.template.loaders.app_directories.Loader',
            ])],
            'builtins': ['accounts.interface'],
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'accounts.context_processors.medigurdian_branding',
                'accounts.interface.context',
            ],
        },
    },
]

WSGI_APPLICATION = 'eldercare_project.wsgi.application'
ASGI_APPLICATION = 'eldercare_project.asgi.application'


# ---------------------------------------------------------------------------
# Database — SQLite locally, PostgreSQL in production via DATABASE_URL
# ---------------------------------------------------------------------------
DATABASE_URL = get_env('DATABASE_URL', None)
if DATABASE_URL:
    import dj_database_url

    DATABASES = {'default': dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
    DATABASES['default'].setdefault('CONN_MAX_AGE', 600)
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

LOGIN_URL = 'account_login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = '/'

SITE_ID = 1
SITE_DOMAIN = get_env('SITE_DOMAIN', 'localhost:8000')
SITE_NAME = get_env('SITE_NAME', 'Mediguardian')
SITE_PROTOCOL = get_env('SITE_PROTOCOL', 'http' if DEBUG else 'https')

# django-allauth
ACCOUNT_LOGIN_METHODS = {'username', 'email'}
ACCOUNT_SIGNUP_FIELDS = ['email*', 'username*', 'password1*', 'password2*']
ACCOUNT_EMAIL_VERIFICATION = get_env(
    'ACCOUNT_EMAIL_VERIFICATION', 'none' if DEBUG else 'optional'
)
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_LOGIN_ON_PASSWORD_RESET = True
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_LOGOUT_ON_GET = False
ACCOUNT_ADAPTER = 'accounts.adapters.MedigurdianAccountAdapter'
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_RATE_LIMITS = {
    # Failed login attempts per IP/account
    'login_failed': '5/5m',
    'signup': '10/h',
    'reset_password': '5/h',
}

# Google OAuth — credentials always come from the environment.
GOOGLE_CLIENT_ID = get_env('GOOGLE_CLIENT_ID', '')
GOOGLE_CLIENT_SECRET = get_env('GOOGLE_CLIENT_SECRET', '')
GOOGLE_AUTH_ENABLED = get_env('GOOGLE_AUTH_ENABLED', 'True', bool) and bool(
    GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET
)

SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_ADAPTER = 'accounts.adapters.MedigurdianSocialAccountAdapter'
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': GOOGLE_CLIENT_ID,
            'secret': GOOGLE_CLIENT_SECRET,
            'key': '',
        },
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online'},
        'OAUTH_PKCE_ENABLED': True,
    }
}


# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = get_env('TIME_ZONE', 'Asia/Kolkata')
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static & media files
# ---------------------------------------------------------------------------
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        # Plain (non-manifest) storage keeps the site working even if a third
        # party template references an asset that was not collected.
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# Upload guard rails
MAX_UPLOAD_SIZE = get_env('MAX_UPLOAD_SIZE', str(10 * 1024 * 1024))
MAX_UPLOAD_SIZE = int(MAX_UPLOAD_SIZE)
ALLOWED_IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
BREVO_API_KEY = get_env('BREVO_API_KEY', '')
BREVO_SENDER_EMAIL = get_env('BREVO_SENDER_EMAIL', '')
CARE_PUBLIC_URL = get_env('CARE_PUBLIC_URL', '')
EMAIL_BACKEND = get_env(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend' if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend',
)
EMAIL_HOST = get_env('EMAIL_HOST', 'localhost')
EMAIL_PORT = get_env('EMAIL_PORT', '25', int)
EMAIL_USE_TLS = get_env('EMAIL_USE_TLS', 'False', bool)
EMAIL_USE_SSL = get_env('EMAIL_USE_SSL', 'False', bool)
EMAIL_HOST_USER = get_env('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = get_env('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = get_env('DEFAULT_FROM_EMAIL', 'Mediguardian <no-reply@medigurdian.local>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = get_env('SESSION_COOKIE_AGE', str(30 * 86400), int)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = False  # required by fetch() based progressive enhancement
CSRF_COOKIE_SAMESITE = 'Lax'
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'

SECURE_SSL_REDIRECT = get_env('SECURE_SSL_REDIRECT', str(not DEBUG), bool)
SESSION_COOKIE_SECURE = get_env('SESSION_COOKIE_SECURE', str(not DEBUG), bool)
CSRF_COOKIE_SECURE = get_env('CSRF_COOKIE_SECURE', str(not DEBUG), bool)
SECURE_HSTS_SECONDS = get_env('SECURE_HSTS_SECONDS', '86400' if ON_RENDER else '0', int) if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = get_env('SECURE_HSTS_INCLUDE_SUBDOMAINS', 'False', bool)
SECURE_HSTS_PRELOAD = False

# Content-Security-Policy is applied by accounts.middleware.SecurityHeadersMiddleware
# so that it can be relaxed automatically for the dev preview environment.
CONTENT_SECURITY_POLICY = None

# Request limits
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# Rate limiting (used by accounts.throttling)
RATE_LIMIT_SENSITIVE_ACTIONS = get_env('RATE_LIMIT_SENSITIVE_ACTIONS', '30/5m')


# ---------------------------------------------------------------------------
# AI assistant (see accounts/services/ai.py)
# ---------------------------------------------------------------------------
# AI_PROVIDER: "demo" (offline knowledge base), "openai" or "gemini".
# The API key is only ever read on the server and never rendered to a template.
AI_ENABLED = get_env('AI_ENABLED', 'True', bool)
AI_PROVIDER = get_env('AI_PROVIDER', 'demo')
AI_API_KEY = get_env('AI_API_KEY', '')
AI_MODEL = get_env('AI_MODEL', '')
AI_BASE_URL = get_env('AI_BASE_URL', '')
AI_TIMEOUT = get_env('AI_TIMEOUT', '20', int)


# ---------------------------------------------------------------------------
# Celery / background tasks (optional — the app runs fine without a worker)
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = get_env('REDIS_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = get_env('REDIS_URL', 'redis://localhost:6379/0')
CELERY_TASK_ALWAYS_EAGER = get_env('CELERY_TASK_ALWAYS_EAGER', 'False', bool)
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    'generate-daily-doses': {
        'task': 'accounts.tasks.generate_daily_doses',
        'schedule': 60 * 60,  # hourly: idempotent
    },
    'send-due-reminders': {
        'task': 'accounts.tasks.send_due_reminders',
        'schedule': 60 * 5,  # every 5 minutes
    },
    'mark-missed-doses': {
        'task': 'accounts.tasks.mark_missed_doses',
        'schedule': 60 * 30,
    },
    'daily-summaries': {
        'task': 'accounts.tasks.send_daily_summaries_task',
        'schedule': 60 * 60 * 24 * 0 + 3600,  # hourly; the task de-duplicates
    },
}


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_DIR = BASE_DIR / 'logs'
os.makedirs(LOG_DIR, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {'format': '{levelname} {asctime} {name} {message}', 'style': '{'},
    },
    'handlers': {
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
        'file': {
            'level': 'ERROR',
            'class': 'logging.FileHandler',
            'filename': LOG_DIR / 'django.log',
            'formatter': 'verbose',
        },
    },
    'root': {'handlers': ['console'], 'level': 'INFO'},
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'accounts': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.security': {
            'handlers': ['console', 'file'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}
