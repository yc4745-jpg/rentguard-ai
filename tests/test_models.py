import asyncio
from types import SimpleNamespace

import pytest

from rentguard.models import GeminiJsonModel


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
