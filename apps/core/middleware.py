from .context import RequestMeta, bind_request_meta


class RequestMetaMiddleware:
    """Binds request id, client IP and user agent for audit records."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        meta = RequestMeta(
            request_id=request.headers.get("X-Request-ID") or RequestMeta().request_id,
            ip=request.META.get("REMOTE_ADDR"),
            user_agent=(request.headers.get("User-Agent") or "")[:400] or None,
        )
        request.request_id = meta.request_id
        with bind_request_meta(meta):
            response = self.get_response(request)
        response["X-Request-ID"] = meta.request_id
        return response
