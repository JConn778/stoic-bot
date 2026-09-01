"""Tests for the model backends.

The local provider is the one worth testing hard: it is what someone runs when
they do not want to pay for anything, and its failure modes (server not
started, model not pulled) are the ones a newcomer will actually hit.
"""

import json
import urllib.error
from contextlib import contextmanager

import pytest

from stoic import config
from stoic.providers import ProviderError, build_provider
from stoic.providers.openai_compatible import OpenAICompatibleProvider, strip_reasoning
from tests.test_engine import make_settings


class FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_returning(payload, captured=None):
    def _open(request, timeout):
        if captured is not None:
            captured["request"] = request
            captured["timeout"] = timeout
            captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(payload)

    return _open


def opener_raising(exc):
    def _open(request, timeout):
        raise exc

    return _open


def completion(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def local_provider(opener, **overrides):
    settings = make_settings(provider="local", model="llama3.1:8b", api_key=None, **overrides)
    return OpenAICompatibleProvider(settings, opener=opener)


def hosted_provider(opener, *, api_key=None, **overrides):
    """A free hosted tier, which speaks the same dialect but fails differently."""
    settings = make_settings(
        provider="local",
        model="meta-llama/llama-3.3-70b-instruct:free",
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        **overrides,
    )
    return OpenAICompatibleProvider(settings, opener=opener)


# ----------------------------------------------------------------- happy path


def test_returns_the_assistant_text():
    provider = local_provider(opener_returning(completion("Grounded [[discourses:1.25]].")))
    assert provider.complete("SYSTEM", [{"role": "user", "content": "hi"}]) == (
        "Grounded [[discourses:1.25]]."
    )


def test_sends_the_system_prompt_as_the_first_message():
    captured = {}
    provider = local_provider(opener_returning(completion("ok"), captured))
    provider.complete("SYSTEM PROMPT", [{"role": "user", "content": "question"}])

    body = captured["body"]
    assert body["messages"][0] == {"role": "system", "content": "SYSTEM PROMPT"}
    assert body["messages"][1] == {"role": "user", "content": "question"}
    assert body["model"] == "llama3.1:8b"
    assert body["stream"] is False
    # Anthropic-only parameters must never leak to an OpenAI-compatible server.
    assert "thinking" not in body
    assert "output_config" not in body


def test_posts_to_the_chat_completions_path():
    captured = {}
    provider = local_provider(opener_returning(completion("ok"), captured))
    provider.complete("s", [])
    assert captured["request"].full_url == "http://localhost:11434/v1/chat/completions"
    assert captured["timeout"] == 120


def test_sends_no_authorization_header_when_no_key_is_configured():
    captured = {}
    provider = local_provider(opener_returning(completion("ok"), captured))
    provider.complete("s", [])
    headers = {k.lower(): v for k, v in captured["request"].headers.items()}
    assert "authorization" not in headers


def test_sends_a_bearer_token_when_a_key_is_configured():
    captured = {}
    settings = make_settings(provider="local", model="m", api_key="sk-test")
    provider = OpenAICompatibleProvider(settings, opener=opener_returning(completion("ok"), captured))
    provider.complete("s", [])
    headers = {k.lower(): v for k, v in captured["request"].headers.items()}
    assert headers["authorization"] == "Bearer sk-test"


# -------------------------------------------------------------------- output


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("<think>musing</think>The answer.", "The answer."),
        ("<thinking>a</thinking>\n\nReal text.", "Real text."),
        ("Plain answer.", "Plain answer."),
        ("Before <REASONING>x</REASONING> after", "Before  after"),
    ],
)
def test_reasoning_scratchpads_are_stripped(raw, expected):
    assert strip_reasoning(raw) == expected


def test_a_reply_that_is_all_reasoning_is_reported_not_returned_blank():
    provider = local_provider(opener_returning(completion("<think>ran out of room")))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    assert "empty answer" in str(excinfo.value)


# -------------------------------------------------------------------- errors


def test_a_missing_model_says_how_to_install_it():
    error = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
    provider = local_provider(opener_raising(error))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    assert "ollama pull llama3.1:8b" in str(excinfo.value)


def test_rejected_credentials_point_at_the_right_setting():
    error = urllib.error.HTTPError("url", 401, "Unauthorized", {}, None)
    provider = local_provider(opener_raising(error))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    assert "STOIC_API_KEY" in str(excinfo.value)


def test_an_html_error_page_is_not_pasted_into_the_terminal():
    """A server that answers with an error PAGE rather than JSON — a proxy, a
    misconfigured port — would otherwise bury the status code under markup.
    """
    class HtmlError(urllib.error.HTTPError):
        def read(self):
            return b"<!DOCTYPE HTML>\n<html lang='en'>\n<head><title>Error</title></head>"

    provider = local_provider(opener_raising(HtmlError("url", 501, "Unsupported", {}, None)))
    message = str(pytest.raises(ProviderError, provider.complete, "s", []).value)
    assert "501" in message
    assert "<html" not in message.lower()
    assert "DOCTYPE" not in message


def test_a_json_error_body_is_kept_but_flattened():
    class JsonError(urllib.error.HTTPError):
        def read(self):
            return b'{\n  "error": {\n    "message": "context length exceeded"\n  }\n}'

    provider = local_provider(opener_raising(JsonError("url", 400, "Bad", {}, None)))
    message = str(pytest.raises(ProviderError, provider.complete, "s", []).value)
    assert "context length exceeded" in message
    assert "\n" not in message.split("400")[-1]


def test_a_missing_hosted_model_does_not_tell_you_to_pull_it():
    """`ollama pull` is not a thing you can do to openrouter.ai.

    Free tiers retire model names regularly, so this 404 is the one a new user
    is most likely to hit, and sending them to install a local model would
    send them to set up the exact thing they chose a hosted tier to avoid.
    """
    error = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
    provider = hosted_provider(opener_raising(error))
    message = str(pytest.raises(ProviderError, provider.complete, "s", []).value)
    assert "ollama" not in message.lower()
    assert "STOIC_MODEL" in message


def test_a_hosted_endpoint_says_when_the_key_is_simply_missing():
    """An unset key and a wrong key need different fixes; the 401 is identical."""
    error = urllib.error.HTTPError("url", 401, "Unauthorized", {}, None)
    provider = hosted_provider(opener_raising(error), api_key=None)
    message = str(pytest.raises(ProviderError, provider.complete, "s", []).value)
    assert "not set" in message
    assert "a local Ollama does not" not in message


def test_an_unreachable_hosted_endpoint_does_not_say_to_start_a_server():
    error = urllib.error.URLError("nodename nor servname provided")
    provider = hosted_provider(opener_raising(error))
    message = str(pytest.raises(ProviderError, provider.complete, "s", []).value)
    assert "ollama serve" not in message
    assert "openrouter.ai" in message


def test_a_server_that_is_not_running_says_so_plainly():
    error = urllib.error.URLError(ConnectionRefusedError("Connection refused"))
    provider = local_provider(opener_raising(error))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    message = str(excinfo.value)
    assert "ollama serve" in message
    assert "11434" in message


def test_a_timeout_suggests_a_way_forward():
    provider = local_provider(opener_raising(TimeoutError()))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    assert "STOIC_TIMEOUT" in str(excinfo.value)


def test_an_error_payload_is_surfaced():
    provider = local_provider(opener_returning({"error": {"message": "context too long"}}))
    with pytest.raises(ProviderError) as excinfo:
        provider.complete("s", [])
    assert "context too long" in str(excinfo.value)


# ------------------------------------------------------------ provider choice


@contextmanager
def env(monkeypatch, **values):
    for key in (
        "STOIC_PROVIDER", "STOIC_API_KEY", "STOIC_BASE_URL",
        "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    yield


def test_no_configuration_at_all_defaults_to_a_free_local_model(monkeypatch):
    with env(monkeypatch):
        settings = config.load_settings()
    assert settings.provider == config.LOCAL
    assert settings.base_url.endswith(":11434/v1")


def test_an_anthropic_key_selects_anthropic(monkeypatch):
    with env(monkeypatch, ANTHROPIC_API_KEY="sk-ant-x"):
        settings = config.load_settings()
    assert settings.provider == config.ANTHROPIC


def test_an_anthropic_key_is_never_sent_to_a_local_backend(monkeypatch):
    """A credential belongs only to the service it was issued for.

    Someone with an Anthropic key in their environment who runs the local
    backend must not have that key forwarded to whatever STOIC_BASE_URL names —
    their own Ollama, or a third-party free tier that would then have it.
    """
    with env(monkeypatch, ANTHROPIC_API_KEY="sk-ant-secret", STOIC_PROVIDER="local"):
        settings = config.load_settings()
    assert settings.provider == config.LOCAL
    assert settings.api_key is None


def test_a_local_shim_is_not_mistaken_for_anthropic_credentials(monkeypatch):
    """The usual recipe for pointing other tools at a local model exports
    ANTHROPIC_BASE_URL=http://localhost:11434 alongside a placeholder
    ANTHROPIC_AUTH_TOKEN=ollama. Those are not Anthropic credentials, and
    reading them as such sends someone to debug a connection to Anthropic that
    they never asked for.
    """
    with env(
        monkeypatch,
        ANTHROPIC_BASE_URL="http://localhost:11434",
        ANTHROPIC_AUTH_TOKEN="ollama",
    ):
        settings = config.load_settings()
    assert settings.provider == config.LOCAL
    assert settings.api_key is None


def test_a_real_anthropic_base_url_still_selects_anthropic(monkeypatch):
    with env(
        monkeypatch,
        ANTHROPIC_BASE_URL="https://api.anthropic.com",
        ANTHROPIC_API_KEY="sk-ant-x",
    ):
        settings = config.load_settings()
    assert settings.provider == config.ANTHROPIC


def test_an_explicit_choice_beats_a_present_key(monkeypatch):
    with env(monkeypatch, ANTHROPIC_API_KEY="sk-ant-x", STOIC_PROVIDER="ollama"):
        settings = config.load_settings()
    assert settings.provider == config.LOCAL


@pytest.mark.parametrize("alias", ["local", "ollama", "lmstudio", "openai-compatible"])
def test_the_local_aliases_all_resolve(monkeypatch, alias):
    with env(monkeypatch, STOIC_PROVIDER=alias):
        assert config.load_settings().provider == config.LOCAL


def test_an_unknown_provider_is_rejected_with_the_valid_options(monkeypatch):
    with env(monkeypatch, STOIC_PROVIDER="gpt4all"):
        with pytest.raises(ValueError) as excinfo:
            config.load_settings()
    assert "local" in str(excinfo.value) and "anthropic" in str(excinfo.value)


def test_local_defaults_favour_smaller_prompts_and_more_repair_rounds(monkeypatch):
    with env(monkeypatch):
        local = config.load_settings()
    with env(monkeypatch, ANTHROPIC_API_KEY="sk-ant-x"):
        hosted = config.load_settings()

    # A weaker model fabricates more, so it gets more chances to be corrected.
    assert local.repair_attempts > hosted.repair_attempts
    # One local server gains nothing from concurrent council voices.
    assert local.max_parallel_voices == 1
    # Smaller context windows: hand it fewer passages.
    assert local.passages_per_query < hosted.passages_per_query


def test_the_factory_builds_the_selected_backend():
    provider = build_provider(make_settings(provider="local"))
    assert isinstance(provider, OpenAICompatibleProvider)
