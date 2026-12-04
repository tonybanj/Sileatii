"""Transactional outbox (ADR-0008): side effects are rows written in the caller's transaction."""

import json

from django.core.serializers.json import DjangoJSONEncoder

from .models import Outbox


def enqueue(topic: str, payload: dict) -> Outbox:
    # Round-trip through DjangoJSONEncoder so Decimal/UUID/dates are stored as strings, never floats.
    safe = json.loads(json.dumps(payload, cls=DjangoJSONEncoder))
    return Outbox.objects.create(topic=topic, payload=safe)
