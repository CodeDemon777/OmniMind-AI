import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.llm.base import ChatMessage
from app.modules.llm.ollama_provider import OllamaProvider


def test_ollama_status_reports_quantization_level():
    provider = OllamaProvider()
    fake_resp = MagicMock()
    fake_resp.raise_for_status.return_value = None
    fake_resp.json.return_value = {
        "models": [
            {
                "name": "qwen3:4b",
                "details": {"parameter_size": "4B", "quantization_level": "Q4_K_M"},
            }
        ]
    }
    fake_client = AsyncMock()
    fake_client.get.return_value = fake_resp
    fake_client.__aenter__.return_value = fake_client
    fake_client.__aexit__.return_value = None

    with patch("app.modules.llm.ollama_provider.httpx.AsyncClient", return_value=fake_client):
        status = asyncio.run(provider.get_status())

    assert status.available is True
    assert status.models[0].id == "qwen3:4b"
    assert "Q4_K_M" in status.models[0].description


def test_ollama_generate_and_stream_pass_num_ctx_4096():
    provider = OllamaProvider()
    captured_payloads = []

    async def fake_post(url, json):
        captured_payloads.append(json)
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {
            "message": {"content": "ok"},
            "prompt_eval_count": 5,
            "eval_count": 1,
        }
        return resp

    fake_client = AsyncMock()
    fake_client.post.side_effect = fake_post
    fake_client.__aenter__.return_value = fake_client
    fake_client.__aexit__.return_value = None

    with patch("app.modules.llm.ollama_provider.httpx.AsyncClient", return_value=fake_client):
        res = asyncio.run(
            provider.generate([ChatMessage(role="user", content="hi")], "qwen3:4b")
        )

    assert res.content == "ok"
    assert captured_payloads[0]["options"]["num_ctx"] == 4096
    assert "think" not in captured_payloads[0]

    # Verify streaming payload also includes num_ctx
    stream_payloads = []

    class FakeStreamResp:
        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            yield json.dumps({"message": {"content": "hi"}, "done": False})
            yield json.dumps({"done": True, "prompt_eval_count": 4, "eval_count": 1})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    class FakeStreamClient:
        def stream(self, method, url, json):
            stream_payloads.append(json)
            return FakeStreamResp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    async def collect():
        return [
            chunk
            async for chunk in provider.stream(
                [ChatMessage(role="user", content="hi")], "qwen3:4b"
            )
        ]

    with patch("app.modules.llm.ollama_provider.httpx.AsyncClient", return_value=FakeStreamClient()):
        chunks = asyncio.run(collect())

    assert chunks[0].delta == "hi"
    assert chunks[-1].done is True
    assert stream_payloads[0]["options"]["num_ctx"] == 4096
    assert "think" not in stream_payloads[0]


def test_ollama_generate_passes_json_schema_format():
    provider = OllamaProvider()
    captured = {}

    async def fake_post(url, json):
        captured.update(json)
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {
            "message": {"content": '{"summary":"ok"}'},
            "prompt_eval_count": 5,
            "eval_count": 4,
        }
        return resp

    fake_client = AsyncMock()
    fake_client.post.side_effect = fake_post
    fake_client.__aenter__.return_value = fake_client
    fake_client.__aexit__.return_value = None

    schema = {"type": "object", "required": ["summary"], "properties": {"summary": {"type": "string"}}}
    with patch("app.modules.llm.ollama_provider.httpx.AsyncClient", return_value=fake_client):
        res = asyncio.run(
            provider.generate(
                [ChatMessage(role="user", content="json")],
                "qwen3:4b",
                json_schema=schema,
            )
        )

    assert res.content == '{"summary":"ok"}'
    assert captured["format"] == schema
