"""Safe provider diagnostics without prompts, document text, or raw errors."""
import asyncio


def safe_error_detail(exc: BaseException, *, role: str) -> str:
    code = getattr(exc, "code", None)
    if not isinstance(code, int):
        code = getattr(exc, "status_code", None)
    if not isinstance(code, int):
        code = None
    category = {
        400: "invalid_request", 401: "authentication", 403: "permission_denied",
        404: "resource_not_found", 408: "provider_timeout", 429: "rate_or_quota_limit",
        500: "provider_error", 502: "provider_error", 503: "provider_unavailable",
        504: "provider_timeout",
    }.get(code, type(exc).__name__)
    return f"role={role}; error={type(exc).__name__}; code={code}; category={category}"


async def recorded_generate(provider, **kwargs):
    provider.calls_attempted = getattr(provider, "calls_attempted", 0) + 1
    try:
        response = await provider.client.aio.models.generate_content(**kwargs)
    except BaseException:
        # A cancelled/failed request may have been billed without returning usage.
        provider.usage_incomplete = True
        raise
    if getattr(response, "usage_metadata", None) is None:
        provider.usage_incomplete = True
    return response


async def resilient_extraction_generate(provider, **kwargs):
    for attempt in range(2):
        try:
            return await recorded_generate(provider, **kwargs)
        except Exception as exc:
            if attempt == 0 and getattr(exc, "code", None) in {429, 500, 502, 503, 504}:
                await asyncio.sleep(0.3)
                continue
            raise
