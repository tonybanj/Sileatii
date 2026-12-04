import os

os.environ.setdefault("DB_NAME", "sileatii_test")
os.environ.setdefault("BASE_DOMAIN", "sileatii.test")

from .dev import *  # noqa: E402,F403

DEBUG = False
ALLOWED_HOSTS += ["testserver"]  # noqa: F405
for _alias in DATABASES.values():  # noqa: F405
    _alias["CONN_MAX_AGE"] = 0
