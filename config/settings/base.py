"""Base settings shared by every environment.

Configuration is twelve-factor (ADR-0016): everything comes from environment
variables, so the same image runs in the dev workspace, CI and AWS/RHEL.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable {name}")
    return value


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
BASE_DOMAIN = env("BASE_DOMAIN", "sileatii.localhost")
ALLOWED_HOSTS = [f".{BASE_DOMAIN}", BASE_DOMAIN]

# Lean on purpose: no django.contrib.auth/admin/sessions. Identity, sessions and
# the signed tenant context live in our own RLS-protected tables (ADR-0003/0004).
INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "apps.core",
    "apps.identity",
    "apps.tenancy",
    "apps.audit",
    "apps.finance_ledger",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.RequestMetaMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.tenancy.middleware.TenantContextMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]


def _db(role: str, password_env: str, **extra) -> dict:
    """One Django database alias per PostgreSQL role (ADR-0004)."""
    cfg = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": env("DB_HOST", "127.0.0.1"),
        "PORT": env("DB_PORT", "5432"),
        "NAME": env("DB_NAME", "sileatii"),
        "USER": role,
        "PASSWORD": env(password_env),
        "CONN_MAX_AGE": 60,
        "ATOMIC_REQUESTS": False,  # the tenant middleware owns the request transaction
        "OPTIONS": {"application_name": f"sileatii:{role}"},
        "TEST": {"MIGRATE": False},
    }
    cfg.update(extra)
    return cfg


DATABASES = {
    "default": _db("edu_app", "EDU_APP_PASSWORD"),
    "worker": _db("edu_worker", "EDU_WORKER_PASSWORD"),
    "auth": _db("edu_auth", "EDU_AUTH_PASSWORD"),
    "provisioner": _db("edu_provisioner", "EDU_PROVISIONER_PASSWORD"),
    # Migrations only. Objects are created as edu_owner, never as the login role.
    "migrator": _db(
        "edu_migrator",
        "EDU_MIGRATOR_PASSWORD",
        CONN_MAX_AGE=0,
        OPTIONS={"application_name": "sileatii:migrator", "options": "-c role=edu_owner"},
    ),
}
DATABASE_ROUTERS = ["config.db_routers.RoleRouter"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en-ng"
TIME_ZONE = "Africa/Lagos"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Session cookie for our own session table (identity app).
EDU_SESSION_COOKIE = "sid"

# Security headers (ADR / MASTER_PROMPT §3.3). Prod tightens further.
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
