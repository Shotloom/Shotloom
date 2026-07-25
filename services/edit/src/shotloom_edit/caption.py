"""Caption LLM (Fase 8): genera i testi dei post per piattaforma dalla trascrizione.

RAM-first (ADR 0002): il modello reale è un Qwen2.5 GGUF via llama.cpp, importato
in modo lazy e dichiarato come dipendenza *opzionale* (extra `llm`). Le funzioni
sono pure e accettano un `model` iniettabile: i test girano con un modello finto,
senza scaricare né installare nulla.

Un solo artefatto per piattaforma: `exports/<platform>.caption.txt` (editabile;
editor WYSIWYG post-MVP). Niente schema JSON dedicato: è testo per l'utente.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from shotloom_types.io import load_project
from shotloom_types.transcript import Transcript

MODELS_DIR_ENV = "SHOTLOOM_MODELS_DIR"
CAPTION_MODEL_ENV = "SHOTLOOM_CAPTION_MODEL"  # path al file GGUF
MAX_TRANSCRIPT_CHARS = 4000  # contesto: bastano per ricavare tema e tono


class CaptionModel(Protocol):
    """Interfaccia minima: un prompt di testo → una risposta di testo."""

    def complete(self, prompt: str) -> str: ...


@dataclass(frozen=True)
class PlatformCaptionSpec:
    platform: str
    tone: str  # descrizione del registro, iniettata nel prompt
    max_chars: int  # lunghezza indicativa del testo del post
    hashtags: int  # numero di hashtag suggeriti


# Fonte unica del "come scrivere" per piattaforma (allineata ai profili di export).
SPECS: dict[str, PlatformCaptionSpec] = {
    "youtube": PlatformCaptionSpec(
        "youtube", "informativo e chiaro, orientato alla ricerca", 500, 4
    ),
    "tiktok": PlatformCaptionSpec("tiktok", "hook forte nella prima riga, ritmo veloce", 200, 6),
    "instagram": PlatformCaptionSpec(
        "instagram", "curato e coinvolgente, prima riga a effetto", 250, 6
    ),
    "facebook": PlatformCaptionSpec("facebook", "discorsivo e vicino, invito al commento", 350, 3),
}

_INSTRUCTIONS = {
    "it": (
        "Sei un social media manager. Scrivi la caption per un video destinato a {platform}.\n"
        "Registro: {tone}. Lingua: italiano.\n"
        "Struttura l'output esattamente così:\n"
        "Titolo: <titolo breve e accattivante>\n"
        "Testo: <corpo del post, max ~{max_chars} caratteri>\n"
        "Hashtag: <{hashtags} hashtag pertinenti separati da spazio>\n"
        "Basati solo sul contenuto della trascrizione qui sotto; non inventare fatti.\n\n"
        "Trascrizione:\n{transcript}\n"
    ),
    "en": (
        "You are a social media manager. Write the caption for a video meant for {platform}.\n"
        "Tone: {tone}. Language: English.\n"
        "Format the output exactly like this:\n"
        "Titolo: <short catchy title>\n"
        "Testo: <post body, max ~{max_chars} characters>\n"
        "Hashtag: <{hashtags} relevant space-separated hashtags>\n"
        "Use only what the transcript below says; do not invent facts.\n\n"
        "Transcript:\n{transcript}\n"
    ),
}


def models_dir() -> Path:
    return Path(os.environ.get(MODELS_DIR_ENV, Path.home() / ".shotloom" / "models"))


def transcript_text(transcript: Transcript, max_chars: int = MAX_TRANSCRIPT_CHARS) -> str:
    """Testo continuo dei segmenti, troncato al budget di contesto."""
    text = " ".join(seg.text.strip() for seg in transcript.segments if seg.text.strip())
    return text[:max_chars]


def build_prompt(transcript: Transcript, platform: str, language: str) -> str:
    """Prompt completo per una piattaforma. Puro: testabile senza modello."""
    spec = SPECS[platform]
    template = _INSTRUCTIONS.get(language, _INSTRUCTIONS["en"])
    return template.format(
        platform=platform,
        tone=spec.tone,
        max_chars=spec.max_chars,
        hashtags=spec.hashtags,
        transcript=transcript_text(transcript) or "(nessun parlato rilevato)",
    )


def generate_caption(
    transcript: Transcript, platform: str, *, language: str, model: CaptionModel
) -> str:
    """Genera la caption di una piattaforma con il modello dato."""
    if platform not in SPECS:
        raise ValueError(f"piattaforma sconosciuta: {platform}")
    return model.complete(build_prompt(transcript, platform, language)).strip() + "\n"


def default_caption_model(model_path: Path | str | None = None) -> CaptionModel:
    """Adapter llama.cpp per un Qwen2.5 GGUF. Import lazy: richiede l'extra `llm`.

    Path del modello: arg esplicito, env SHOTLOOM_CAPTION_MODEL, o *.gguf in models_dir.
    """
    try:
        from llama_cpp import Llama
    except ImportError as exc:  # pragma: no cover - dipende dall'extra opzionale
        raise RuntimeError(
            "caption LLM non disponibile: installa l'extra 'llm' "
            "(pip install 'shotloom-edit[llm]' oppure llama-cpp-python)"
        ) from exc

    path = _resolve_model_path(model_path)
    llm = Llama(model_path=str(path), n_ctx=8192, verbose=False)

    class _LlamaCaption:
        def complete(self, prompt: str) -> str:  # pragma: no cover - richiede il modello
            out = llm.create_chat_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=512,
            )
            return str(out["choices"][0]["message"]["content"])

    return _LlamaCaption()


def _resolve_model_path(model_path: Path | str | None) -> Path:
    if model_path is not None:
        return Path(model_path)
    env = os.environ.get(CAPTION_MODEL_ENV)
    if env:
        return Path(env)
    candidates = sorted(models_dir().glob("*.gguf"))
    if not candidates:
        raise RuntimeError(
            f"nessun modello GGUF in {models_dir()} "
            f"(imposta {CAPTION_MODEL_ENV} al path del file .gguf)"
        )
    return candidates[0]


def build_captions(
    project_dir: Path | str,
    platforms: list[str] | None = None,
    *,
    model: CaptionModel | None = None,
    language: str | None = None,
) -> dict[str, str]:
    """Scrive exports/<platform>.caption.txt per ogni piattaforma. Ritorna i testi."""
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    transcript_path = project_dir / "analysis" / "transcript.json"
    if not transcript_path.is_file():
        raise FileNotFoundError(
            f"serve la trascrizione prima delle caption: {transcript_path} (lancia l'ASR)"
        )
    transcript = Transcript.model_validate(json.loads(transcript_path.read_text(encoding="utf-8")))
    lang = language or project.settings.language
    names = platforms or [p.value for p in project.settings.target_platforms]
    caption_model = model or default_caption_model()

    exports = project_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    result: dict[str, str] = {}
    for name in names:
        text = generate_caption(transcript, name, language=lang, model=caption_model)
        (exports / f"{name}.caption.txt").write_text(text, encoding="utf-8")
        result[name] = text
    return result
