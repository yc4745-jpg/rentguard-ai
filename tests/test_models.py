import asyncio
from types import SimpleNamespace

import pytest

from rentguard.models import GeminiJsonModel, ModelResponseError


class FakeModels:
    def __init__(self):
        self.kwargs = None

    async def generate_content(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            text='{"findings": []}',
            usage_metadata=SimpleNamespace(
                prompt_token_count=11,
                cached_content_token_count=3,
                candidates_token_count=5,
            ),
        )


class FakeClient:
    def __init__(self):
        self.aio = SimpleNamespace(models=FakeModels())


class EmptyThenJsonModels(FakeModels):
    def __init__(self):
        super().__init__()
        self.calls = 0

    async def generate_content(self, **kwargs):
        self.calls += 1
        response = await super().generate_content(**kwargs)
        if self.calls == 1:
            response.text = ""
        return response


def test_investigator_json_adapter_tracks_usage_and_reasoning_level():
    client = FakeClient()
    model = GeminiJsonModel(role="investigator", model="test-model", client=client)
    result = asyncio.run(model("instructions", "context"))
    assert result == '{"findings": []}'
    assert model.input_tokens == 11
    assert model.cached_input_tokens == 3
    assert model.output_tokens == 5
    assert client.aio.models.kwargs["model"] == "test-model"
    config = client.aio.models.kwargs["config"]
    assert config.response_mime_type == "application/json"
    assert config.thinking_config.thinking_level == "MEDIUM"


def test_json_adapter_rejects_unknown_role():
    with pytest.raises(ValueError, match="role must be"):
        GeminiJsonModel(role="planner", client=FakeClient())


def test_json_adapter_retries_one_empty_response() -> None:
    client = FakeClient()
    client.aio.models = EmptyThenJsonModels()
    model = GeminiJsonModel(role="investigator", model="test-model", client=client)

    result = asyncio.run(model("instructions", "context"))

    assert result == '{"findings": []}'
    assert client.aio.models.calls == 2
    assert model.input_tokens == 22


class ResponseSequence(FakeModels):
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    async def generate_content(self, **kwargs):
        self.calls += 1
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(text=result, usage_metadata=None)


@pytest.mark.parametrize("first", ["broken JSON", "[]", ""])
def test_adapter_recovers_invalid_json_once(first):
    client = FakeClient()
    client.aio.models = ResponseSequence(first, '{"findings": []}')
    model = GeminiJsonModel(role="investigator", client=client)
    assert asyncio.run(model("instructions", "context")) == '{"findings": []}'
    assert client.aio.models.calls == 2


@pytest.mark.parametrize("code,calls", [(503, 2), (429, 2), (403, 1)])
def test_provider_retries_only_transient_errors_without_leaking_details(code, calls):
    error = RuntimeError("private provider message")
    error.code = code
    client = FakeClient()
    client.aio.models = ResponseSequence(error, error)
    model = GeminiJsonModel(role="critic", client=client)
    with pytest.raises(ModelResponseError) as captured:
        asyncio.run(model("instructions", "context"))
    assert client.aio.models.calls == calls
    assert captured.value.role == "critic"
    assert captured.value.code == code
    assert "private" not in str(captured.value)


def test_adapter_stops_after_two_malformed_responses():
    client = FakeClient()
    client.aio.models = ResponseSequence("bad", "bad")
    model = GeminiJsonModel(role="investigator", client=client)
    with pytest.raises(ModelResponseError, match="invalid JSON"):
        asyncio.run(model("instructions", "context"))
    assert client.aio.models.calls == 2
