"""Sarvam speech, text and vision requests with per-model credit reservations."""

import base64
import json
import wave

import httpx
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from .. import config
from ..shared.job import wav_seconds
from .budget import Ledger
from .voices import load_voice_model

LISTENER = "saaras:v4"
WRITER = "sarvam-105b"
SAMPLE_RATE = 48000
MAX_LISTEN_SECONDS = 30.0  # limit of the REST endpoint

# Credits (rupees), pay-as-you-go, from docs.sarvam.ai/api/getting-started/pricing on 25 December 2026.
LISTEN_PER_MINUTE = 0.49
ARTIST = "glm5.3-flash"
STORYBOARD = "deepseekv4.1-flash-1214"
TOKEN_PRICES = {WRITER: (10, 25), ARTIST: (13.5, 45), STORYBOARD: (14, 55)}
DEPARTMENTS = {"character": ARTIST, "design": ARTIST, "inspect": ARTIST, "parts": ARTIST, "location": ARTIST, "review": ARTIST,
               "construct": STORYBOARD, "shots": STORYBOARD, "edit": STORYBOARD}


class SarvamError(RuntimeError):
    """A message that is safe to show: no key, no request headers, no private model name."""


class Unfinished(SarvamError):
    """The model stopped before its answer was complete, or left the agreed format. Worth one more try."""


_MEANING = {
    400: "Sarvam did not accept the request.", 402: "The Sarvam credits are used up.",
    403: "The Sarvam API key is missing or wrong. Check Settings.", 404: "Sarvam does not know this model or voice.",
    422: "Sarvam could not process this input.", 429: "Too many requests. Wait a minute and try again.",
}


class Sarvam:
    def __init__(self, key=None, ledger=None, voice_model=None, sdk=None, studio=None):
        key = key if key is not None else config.api_key()
        if not key and sdk is None:
            raise SarvamError("Add your Sarvam API key in Settings first.")
        self.studio = config.settings().get("studio_models", True) if studio is None else studio
        self._key = key
        self.ledger = ledger or Ledger()
        self.voice = voice_model or load_voice_model(config.settings()["voice_model"])
        self._sdk = sdk or SarvamAI(api_subscription_key=key, timeout=120)

    def _safe(self, text):
        private = [self._key, *self.voice.private_strings]
        for secret in filter(None, private):
            text = text.replace(secret, "[private]")
        return text

    def _call(self, what, credits, purpose, send, **usage):
        """No automatic retries: a retry the ledger cannot see could spend past the limit."""
        try:
            with self.ledger.request(what, credits, purpose, **usage) as settle:
                return send(settle)
        except ApiError as error:
            body = error.body if isinstance(error.body, dict) else {}
            detail = body.get("error") if isinstance(body.get("error"), dict) else {}
            message = _MEANING.get(error.status_code, f"Sarvam had a problem (HTTP {error.status_code}). Try again.")
            raise SarvamError(self._safe(f"{message} {detail.get('message') or ''}".strip())) from None
        except httpx.HTTPError as error:
            raise SarvamError(f"Could not reach Sarvam ({type(error).__name__}). Check the internet connection.") from None

    # --- Saaras: listening ---

    def listen(self, path, language="unknown", keyterms=(), purpose="app"):
        """Speech to text. Returns (text, language code or None)."""
        seconds = wav_seconds(path)
        if seconds > MAX_LISTEN_SECONDS:
            raise SarvamError(f"The recording is {seconds:.0f} seconds long. The limit is {MAX_LISTEN_SECONDS:.0f}.")

        def send(settle):
            extra = {"keyterms": list(keyterms)} if keyterms else {}
            with open(path, "rb") as audio:
                reply = self._sdk.speech_to_text.transcribe(
                    file=("speech.wav", audio, "audio/wav"), model=LISTENER, mode="transcribe",
                    language_code=language, request_options={"max_retries": 0}, **extra)
            return reply.transcript, reply.language_code

        return self._call(f"{LISTENER}, {seconds:.1f} s", LISTEN_PER_MINUTE * max(1.0, seconds) / 60, purpose, send)

    # --- Sarvam 105B: writing and directing ---

    def write(self, messages, name, schema, max_tokens, purpose="app", *, picture=None):
        """Ask for an answer in a fixed JSON format. The caller still checks the content.

        The format only limits what the model can write, it does not tell the model what is expected.
        Without the schema in the text, answers often got stuck and were cut off.
        """
        first, *rest = messages
        messages = [{**first, "content": f"{first['content']}\n\nAnswer with one JSON object that follows this JSON schema:\n{json.dumps(schema)}"}, *rest]
        model = DEPARTMENTS.get(name, WRITER) if self.studio else WRITER
        incoming, outgoing = TOKEN_PRICES[model]
        if model == ARTIST:
            max_tokens += 1600  # GLM bills its reasoning from the same output allowance.
        size = len(json.dumps(schema).encode()) + sum(len(m["content"].encode()) + 32 for m in messages)
        if picture is not None:
            if model != ARTIST or name not in ("review", "design", "inspect", "character") or not picture.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Still review requires the studio models and a PNG.")
            width, height = (int.from_bytes(picture[i:i+4], "big") for i in (16, 20))
            if not (0 < width <= 768 and 0 < height <= 768 and len(picture) <= 2500000):
                raise ValueError("Use a preview image up to 768 pixels per side.")
            url = "data:image/png;base64," + base64.b64encode(picture).decode("ascii")
            messages[-1] = {"role": "user", "content": [{"type": "text", "text": messages[-1]["content"]},
                                                         {"type": "image_url", "image_url": {"url": url}}]}
            size += 4096
        worst = (size * incoming + max_tokens * outgoing) / 1e6

        def send(settle):
            reply = self._sdk.chat.completions_v2(
                model=model, messages=messages, max_tokens=max_tokens, temperature=0.6,
                reasoning_effort="none" if model == STORYBOARD else "low",
                response_format={"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}},
                request_options={"max_retries": 0, "timeout_in_seconds": 60})
            if reply.usage:
                settle((reply.usage.prompt_tokens * incoming + reply.usage.completion_tokens * outgoing) / 1e6)
            return reply.choices[0]

        choice = self._call(f"{model}, {name}", worst, purpose, send)
        if choice.finish_reason == "length":
            raise Unfinished(f"The answer from {model} was cut off. Try again, or try a shorter idea.")
        try:
            return json.loads(choice.message.content)
        except (TypeError, ValueError):
            raise Unfinished(f"{model} did not answer in the agreed format. Try again.") from None

    # --- The voice model: acting ---

    def speak(self, text, language, speaker, direction, sound=None, strength=0.6, path=None, purpose="app", performance=None):
        """Make one voice clip as a 16-bit WAV. Returns the settings used, without private values."""
        request = self.voice.request(text, language, speaker, direction, sound, strength)
        if performance:
            request["pitch"] = round(max(-.5, min(.5, request.get("pitch", 0) + performance["pitch"])), 3)
            request["pace"] = round(max(.5, min(2, request.get("pace", 1) * performance["pace"])), 3)
        extra = self.voice.extra_parameters

        def send(settle):
            options = {"max_retries": 0, **({"additional_body_parameters": extra} if extra else {})}
            reply = self._sdk.text_to_speech.convert(**request, speech_sample_rate=SAMPLE_RATE, output_audio_codec="wav", request_options=options)
            return b"".join(map(base64.b64decode, reply.audios))

        cost, length = self.voice.cost(request["text"]), len(request["text"])
        usage = {"unpriced_characters": length} if cost is None else {}
        audio = self._call(f"voice ({self.voice.name}), {length} characters", cost, purpose, send, **usage)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        try:
            seconds = wav_seconds(path)
        except (wave.Error, EOFError):
            path.unlink()
            raise SarvamError("The voice model returned something that is not a WAV file.") from None
        return {"model": self.voice.name, "speaker": speaker, "seconds": round(seconds, 4),
                "settings": {k: v for k, v in request.items() if k in ("pace", "pitch", "loudness", "temperature")}}
