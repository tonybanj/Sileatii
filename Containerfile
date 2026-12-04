# Sileatii web/worker image — Red Hat UBI 9 (ADR-0016/0017). Runs rootless (UID 1001).
FROM registry.access.redhat.com/ubi9/python-312:latest

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /opt/app-root/src
COPY --chown=1001:0 requirements/ requirements/
RUN pip install --upgrade pip && pip install -r requirements/base.txt
COPY --chown=1001:0 . .

USER 1001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
