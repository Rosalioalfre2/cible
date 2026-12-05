"""Adaptador unificado de proveedores de IA (Anthropic, OpenAI, Google, OpenAI-compatible).

Sin API key el adaptador opera en modo mock determinista: nunca sale a la red.
"""

import base64
import hashlib
import math
import re
from dataclasses import dataclass, field

import httpx
from django.conf import settings

from apps.core.crypto import decrypt_secret

TIMEOUT = 60.0


class AIError(Exception):
    """Fallo del proveedor o de configuración; el servicio puede reintentar con el fallback."""


@dataclass
class AIResult:
    texto: str = ""
    vectores: list[list[float]] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    mock: bool = False


def _est(text: str) -> int:
    return max(1, len(text) // 4)


def _http() -> httpx.Client:  # punto único para parchear en tests
    return httpx.Client(timeout=TIMEOUT)


def mock_embedding(text: str) -> list[float]:
    """Bolsa de palabras con hashing: textos con palabras comunes quedan cercanos."""
    dims = settings.AI_EMBEDDING_DIMS
    vec = [0.0] * dims
    for w in re.findall(r"\w+", text.lower()):
        h = int(hashlib.md5(w.encode()).hexdigest(), 16)
        vec[h % dims] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class AIProviderAdapter:
    def __init__(self, config):
        self.config = config
        self.tipo = config.tipo
        self.api_key = decrypt_secret(config.api_key_cifrada) if config.api_key_cifrada else ""
        self.mock = not self.api_key

    # ---------- API pública ----------
    def chat(self, mensajes, modelo, *, system="", temperatura=0.3, max_tokens=1024) -> AIResult:
        if self.mock:
            ultimo = next((m["content"] for m in reversed(mensajes) if m["role"] == "user"), "")
            texto = f"[MOCK:{modelo}] {ultimo[:200]}"
            entrada = _est(system + "".join(m["content"] for m in mensajes))
            return AIResult(texto, tokens_in=entrada, tokens_out=_est(texto), mock=True)
        return self._chat_real(mensajes, modelo, system, temperatura, max_tokens)

    def embed(self, textos: list[str], modelo: str) -> AIResult:
        if self.mock:
            return AIResult(
                vectores=[mock_embedding(t) for t in textos],
                tokens_in=sum(_est(t) for t in textos),
                mock=True,
            )
        if self.tipo == "anthropic":
            raise AIError("Anthropic no ofrece embeddings; usa OpenAI, Google u otro compatible.")
        if self.tipo == "google":
            url = f"{self._google_base()}/models/{modelo}:batchEmbedContents"
            body = {
                "requests": [
                    {"model": f"models/{modelo}", "content": {"parts": [{"text": t}]},
                     "outputDimensionality": settings.AI_EMBEDDING_DIMS}
                    for t in textos
                ]
            }
            data = self._post(url, body, {"x-goog-api-key": self.api_key})
            vecs = [e["values"] for e in data.get("embeddings", [])]
            return AIResult(vectores=vecs, tokens_in=sum(_est(t) for t in textos))
        body = {"model": modelo, "input": textos}
        if modelo.startswith("text-embedding-3"):
            body["dimensions"] = settings.AI_EMBEDDING_DIMS
        data = self._post(
            f"{self._openai_base()}/embeddings",
            body,
            {"Authorization": f"Bearer {self.api_key}"},
        )
        vecs = [d["embedding"] for d in data["data"]]
        return AIResult(vectores=vecs, tokens_in=data.get("usage", {}).get("prompt_tokens", 0))

    def transcribe(self, audio: bytes, nombre: str, modelo: str) -> AIResult:
        if self.mock:
            return AIResult(f"[MOCK] transcripción de {nombre}", tokens_in=_est(nombre), mock=True)
        if self.tipo in ("openai", "openai_compatible"):
            try:
                with _http() as c:
                    r = c.post(
                        f"{self._openai_base()}/audio/transcriptions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        data={"model": modelo},
                        files={"file": (nombre, audio)},
                    )
                    r.raise_for_status()
                    return AIResult(r.json().get("text", ""))
            except httpx.HTTPError as exc:
                raise AIError(f"Error de transcripción: {exc}") from exc
        if self.tipo == "google":
            return self._google_media("Transcribe este audio fielmente.", audio, nombre, modelo)
        raise AIError("Este proveedor no soporta transcripción.")

    def ocr(self, imagen: bytes, mime: str, modelo: str) -> AIResult:
        if self.mock:
            return AIResult("[MOCK] texto reconocido por OCR", tokens_in=_est(mime), mock=True)
        b64 = base64.b64encode(imagen).decode()
        prompt = "Extrae todo el texto visible de la imagen. Responde solo con el texto."
        if self.tipo == "anthropic":
            content = [
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}},
                {"type": "text", "text": prompt},
            ]
            return self._chat_real([{"role": "user", "content": content}], modelo, "", 0.0, 2048)
        if self.tipo == "google":
            return self._google_media(prompt, imagen, mime, modelo, es_mime=True)
        content = [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            {"type": "text", "text": prompt},
        ]
        return self._chat_real([{"role": "user", "content": content}], modelo, "", 0.0, 2048)

    # ---------- implementación real ----------
    def _openai_base(self) -> str:
        return (self.config.base_url or "https://api.openai.com/v1").rstrip("/")

    def _google_base(self) -> str:
        return (self.config.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

    def _post(self, url, body, headers) -> dict:
        try:
            with _http() as c:
                r = c.post(url, json=body, headers=headers)
                r.raise_for_status()
                return r.json()
        except httpx.HTTPError as exc:
            raise AIError(f"Error del proveedor {self.config.nombre}: {exc}") from exc

    def _chat_real(self, mensajes, modelo, system, temperatura, max_tokens) -> AIResult:
        if self.tipo == "anthropic":
            base = (self.config.base_url or "https://api.anthropic.com").rstrip("/")
            body = {
                "model": modelo,
                "max_tokens": max_tokens,
                "temperature": temperatura,
                "messages": mensajes,
            }
            if system:
                body["system"] = system
            d = self._post(
                f"{base}/v1/messages",
                body,
                {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            )
            texto = "".join(b.get("text", "") for b in d.get("content", []))
            u = d.get("usage", {})
            return AIResult(texto, tokens_in=u.get("input_tokens", 0), tokens_out=u.get("output_tokens", 0))
        if self.tipo == "google":
            contents = [
                {"role": "model" if m["role"] == "assistant" else "user",
                 "parts": self._g_parts(m["content"])}
                for m in mensajes
            ]
            body = {
                "contents": contents,
                "generationConfig": {"temperature": temperatura, "maxOutputTokens": max_tokens},
            }
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            d = self._post(
                f"{self._google_base()}/models/{modelo}:generateContent",
                body,
                {"x-goog-api-key": self.api_key},
            )
            return self._g_result(d)
        msgs = ([{"role": "system", "content": system}] if system else []) + list(mensajes)
        d = self._post(
            f"{self._openai_base()}/chat/completions",
            {"model": modelo, "messages": msgs, "temperature": temperatura, "max_tokens": max_tokens},
            {"Authorization": f"Bearer {self.api_key}"},
        )
        u = d.get("usage", {})
        return AIResult(
            d["choices"][0]["message"]["content"] or "",
            tokens_in=u.get("prompt_tokens", 0),
            tokens_out=u.get("completion_tokens", 0),
        )

    @staticmethod
    def _g_parts(content):
        return [{"text": content}] if isinstance(content, str) else content

    @staticmethod
    def _g_result(d) -> AIResult:
        try:
            parts = d["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError) as exc:
            raise AIError("Respuesta vacía de Google Gemini.") from exc
        u = d.get("usageMetadata", {})
        return AIResult(
            "".join(p.get("text", "") for p in parts),
            tokens_in=u.get("promptTokenCount", 0),
            tokens_out=u.get("candidatesTokenCount", 0),
        )

    def _google_media(self, prompt, data, nombre_o_mime, modelo, es_mime=False) -> AIResult:
        import mimetypes

        mime = nombre_o_mime if es_mime else (mimetypes.guess_type(nombre_o_mime)[0] or "audio/mpeg")
        body = {
            "contents": [
                {"parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}},
                ]}
            ]
        }
        d = self._post(
            f"{self._google_base()}/models/{modelo}:generateContent",
            body,
            {"x-goog-api-key": self.api_key},
        )
        return self._g_result(d)
