import asyncio
from time import perf_counter
from types import SimpleNamespace

import pytest

from rentguard.diagnostics import resilient_extraction_generate, safe_error_detail
from rentguard.timing import within_budget


class ProviderError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("PRIVATE_DOCUMENT_TEXT")


def test_safe_http_diagnostic_does_not_include_provider_payload():
    detail = safe_error_detail(ProviderError(403), role="extraction")
    assert "permission_denied" in detail and "403" in detail
    assert "PRIVATE_DOCUMENT_TEXT" not in detail


@pytest.mark.parametrize("code,expected", [(400, 1), (403, 1), (429, 2), (503, 2)])
def test_only_transient_provider_errors_retry_once_and_usage_remains_unknown(code, expected):
    async def generate(**kwargs):
        raise ProviderError(code)
    provider = SimpleNamespace(client=SimpleNamespace(aio=SimpleNamespace(
        models=SimpleNamespace(generate_content=generate))))
    with pytest.raises(ProviderError):
        asyncio.run(resilient_extraction_generate(provider, model="test"))
    assert provider.calls_attempted == expected
    assert provider.usage_incomplete


def test_task_deadline_cancels_stage_and_exhausted_budget_never_starts_another():
    started = []
    async def stage():
        started.append(True)
        await asyncio.sleep(1)
    async def run():
        with pytest.raises(TimeoutError):
            await within_budget(stage(), 180, perf_counter() + .01)
        with pytest.raises(TimeoutError):
            await within_budget(stage(), 180, perf_counter() - 1)
    asyncio.run(run())
    assert len(started) == 1
