import os

os.environ.setdefault("DJANGO_SECRET_KEY", "dev-only-not-secret")
for _k, _v in {
    "EDU_APP_PASSWORD": "dev-app",
    "EDU_WORKER_PASSWORD": "dev-worker",
    "EDU_AUTH_PASSWORD": "dev-auth",
    "EDU_PROVISIONER_PASSWORD": "dev-provisioner",
    "EDU_MIGRATOR_PASSWORD": "dev-migrator",
}.items():
    os.environ.setdefault(_k, _v)

from .base import *  # noqa: E402,F403

DEBUG = True
ALLOWED_HOSTS += ["localhost", "127.0.0.1"]  # noqa: F405
