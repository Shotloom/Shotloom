"""Test download manager con fetcher finto: niente rete, niente file GGUF veri."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from shotloom_cli import models

CONTENT = b"fake-gguf-bytes"
SHA = hashlib.sha256(CONTENT).hexdigest()


class FakeFetcher:
    def __init__(self, content: bytes = CONTENT) -> None:
        self.content = content
        self.calls: list[str] = []

    def __call__(self, url: str, dest: Path) -> None:
        self.calls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.content)


def _manifest(cap_sha: str | None = SHA) -> dict[str, Any]:
    def entry(name: str, file: str, dest: str, sha: str | None) -> dict[str, Any]:
        return {
            "name": name,
            "repo": "org/repo",
            "file": file,
            "revision": "main",
            "sha256": sha,
            "dest": dest,
        }

    return {
        "schema_version": "1.0",
        "asr": {"auto": True, "note": "auto"},
        "caption": {
            "env": "SHOTLOOM_CAPTION_MODEL",
            "tiers": {
                "baseline": [entry("cap-b", "f1.gguf", "caption/f1.gguf", cap_sha)],
                "quality": [entry("cap-q", "f2.gguf", "caption/f2.gguf", None)],
            },
        },
        "vlm": {
            "env": "SHOTLOOM_VLM_MODEL",
            "tiers": {
                "baseline": [
                    entry("vlm-w", "w.gguf", "vlm/w.gguf", None),
                    entry("vlm-c", "c.gguf", "vlm/c.gguf", None),
                ]
            },
        },
    }


def test_resolve_entries_tier_and_auto_skip() -> None:
    m = _manifest()
    entries = models.resolve_entries(m, ["caption", "vlm"], "baseline")
    assert [e["name"] for e in entries] == ["cap-b", "vlm-w", "vlm-c"]
    # asr è auto: nessuna voce da scaricare
    assert (
        models.resolve_entries(m, ["asr", "caption"], "baseline")
        == m["caption"]["tiers"]["baseline"]
    )


def test_resolve_entries_quality_tier() -> None:
    entries = models.resolve_entries(_manifest(), ["caption"], "quality")
    assert [e["name"] for e in entries] == ["cap-q"]


def test_resolve_entries_unknown_tier() -> None:
    with pytest.raises(ValueError, match="tier 'nope'"):
        models.resolve_entries(_manifest(), ["caption"], "nope")


def test_pull_downloads_and_verifies(tmp_path: Path) -> None:
    fetcher = FakeFetcher()
    paths = models.pull(
        targets=["caption", "vlm"],
        tier="baseline",
        dest_dir=tmp_path,
        manifest=_manifest(),
        fetcher=fetcher,
        log=lambda _m: None,
    )
    assert [p.relative_to(tmp_path).as_posix() for p in paths] == [
        "caption/f1.gguf",
        "vlm/w.gguf",
        "vlm/c.gguf",
    ]
    assert all(p.read_bytes() == CONTENT for p in paths)
    assert len(fetcher.calls) == 3


def test_pull_skips_present_and_valid(tmp_path: Path) -> None:
    fetcher = FakeFetcher()
    kw = dict(targets=["caption"], tier="baseline", dest_dir=tmp_path, manifest=_manifest())
    models.pull(fetcher=fetcher, log=lambda _m: None, **kw)  # type: ignore[arg-type]
    assert len(fetcher.calls) == 1
    models.pull(fetcher=fetcher, log=lambda _m: None, **kw)  # type: ignore[arg-type]
    assert len(fetcher.calls) == 1  # sha combacia → nessun nuovo download


def test_pull_rejects_bad_checksum(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="checksum errato"):
        models.pull(
            targets=["caption"],
            tier="baseline",
            dest_dir=tmp_path,
            manifest=_manifest(cap_sha="deadbeef"),
            fetcher=FakeFetcher(),
            log=lambda _m: None,
        )
    assert not (tmp_path / "caption" / "f1.gguf").exists()  # file corrotto rimosso


def test_pull_accepts_null_sha(tmp_path: Path) -> None:
    paths = models.pull(
        targets=["caption"],
        tier="quality",
        dest_dir=tmp_path,
        manifest=_manifest(),
        fetcher=FakeFetcher(),
        log=lambda _m: None,
    )
    assert paths[0].read_bytes() == CONTENT  # sha null: scaricato e tenuto, senza errore


def test_shipped_manifest_is_valid() -> None:
    """Il manifest committato è JSON valido e risolvibile per i tier di default."""
    manifest = models.load_manifest()
    entries = models.resolve_entries(manifest, ["caption", "vlm"], "baseline")
    assert len(entries) >= 2
    assert all({"repo", "file", "revision", "dest"} <= set(e) for e in entries)
    # HF ha spezzato il Q4_K_M 7B in 2 shard: baseline usa un file singolo (Q3).
    caption = [e for e in entries if e["dest"].startswith("caption/")]
    assert len(caption) == 1
    assert caption[0]["file"] == "qwen2.5-7b-instruct-q3_k_m.gguf"
    assert "00001-of-" not in caption[0]["file"]


def test_shipped_manifest_quality_caption_is_sharded() -> None:
    manifest = models.load_manifest()
    entries = models.resolve_entries(manifest, ["caption"], "quality")
    assert len(entries) == 2
    assert all("0000" in e["file"] for e in entries)
