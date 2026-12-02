"""Context edits reuse pixels but invalidate interpretations without losing native IDs."""

import base64
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from cricket.age_context import attach
from cricket.context import attach_summary
from cricket.evidence import VERSION, fingerprint
from cricket.prepare import prepare, save_private


def test_caption_first_legacy_adoption_preserves_pixel_provenance(
    saved: tuple, tmp_path: Path
) -> None:
    asset, audio, value = saved
    attach_summary(value, "edited before adoption")
    save_private(tmp_path / "v.json", value)
    with patch(
        "cricket.prepare.subprocess.run", side_effect=AssertionError("no decode")
    ):
        assert (
            prepare(asset, host="unused", folder=tmp_path, audio=audio)["state"]
            == "reused"
        )


@pytest.fixture
def saved(tmp_path: Path) -> tuple:
    asset = {
        "id": "v",
        "owner": "o",
        "album": "a",
        "fingerprint": "stat:10:20",
        "kind": "video",
        "duration": 30,
        "locator": "source.mp4",
    }
    audio = {
        "audio_state": "speech",
        "transcript": '[{"start":10,"end":11,"text":"four"}]',
        "visual_summary": "A batter",
    }
    value = {
        "asset": "v",
        "version": VERSION,
        "cache_key": fingerprint({"asset": asset, "audio": audio}),
        "windows": [
            {
                "start": 0,
                "end": 30,
                "positions": [10],
                "frames": [base64.b64encode(b"fixture-jpeg").decode()],
                "missing_frames": 0,
                "audio": {},
                "context_summary": "old",
                "immich_faces": [{"face_id": "native-face"}],
            }
        ],
    }
    attach(value, {"status": "known", "age_years": 10})
    save_private(tmp_path / "v.json", value)
    return asset, audio, value


def test_legacy_adoption_and_text_removal_never_decode(
    saved: tuple, tmp_path: Path
) -> None:
    asset, audio, old = saved
    with patch(
        "cricket.prepare.subprocess.run", side_effect=AssertionError("decode forbidden")
    ):
        assert (
            prepare(asset, host="unused", folder=tmp_path, audio=audio)["state"]
            == "reused"
        )
        adopted = json.loads((tmp_path / "v.json").read_text())
        assert adopted["extraction"]["source_version"] == asset["fingerprint"]
        for new_audio in ({**audio, "visual_summary": "Changed caption"}, None):
            before = json.loads((tmp_path / "v.json").read_text())
            assert (
                prepare(asset, host="unused", folder=tmp_path, audio=new_audio)["state"]
                == "reused"
            )
            after = json.loads((tmp_path / "v.json").read_text())
            assert before["cache_key"] != after["cache_key"]
            assert before["extraction_key"] == after["extraction_key"]
            assert after["windows"][0]["frames"] == old["windows"][0]["frames"]
            assert (
                after["windows"][0]["immich_faces"] == old["windows"][0]["immich_faces"]
            )
            assert after["identity_context"] == old["identity_context"]
        assert after["windows"][0]["audio"]["segments"] == []
        assert after["windows"][0]["context_summary"] == ""
        key = after["cache_key"]
        assert attach(after, after["identity_context"])["cache_key"] == key
        prepare(asset, host="unused", folder=tmp_path, audio=None)
        assert json.loads((tmp_path / "v.json").read_text())["cache_key"] == key


@pytest.mark.parametrize(
    "field,value", [("fingerprint", "stat:11:21"), ("owner", "other"), ("duration", 31)]
)
def test_changed_pixel_inputs_cannot_hit(
    saved: tuple, tmp_path: Path, field: str, value: object
) -> None:
    asset, audio, _ = saved
    prepare(asset, host="unused", folder=tmp_path, audio=audio)
    with (
        patch(
            "cricket.prepare.subprocess.run",
            side_effect=RuntimeError("decode requested"),
        ),
        pytest.raises(RuntimeError, match="decode requested"),
    ):
        prepare({**asset, field: value}, host="unused", folder=tmp_path, audio=audio)


def test_legacy_changed_text_is_not_unverified_pixel_hit(
    saved: tuple, tmp_path: Path
) -> None:
    asset, audio, _ = saved
    with (
        patch(
            "cricket.prepare.subprocess.run",
            side_effect=RuntimeError("decode requested"),
        ),
        pytest.raises(RuntimeError, match="decode requested"),
    ):
        prepare(
            asset,
            host="unused",
            folder=tmp_path,
            audio={**audio, "transcript": "[]"},
        )


def test_profile_change_rejects_cache_but_album_rule_does_not(
    saved: tuple, tmp_path: Path
) -> None:
    asset, audio, _ = saved
    prepare(asset, host="unused", folder=tmp_path, audio=audio)
    with patch(
        "cricket.prepare.subprocess.run", side_effect=RuntimeError("decode requested")
    ):
        assert (
            prepare(
                {**asset, "album": "new", "default_batter": "changed"},
                host="unused",
                folder=tmp_path,
                audio=audio,
            )["state"]
            == "reused"
        )
        with (
            patch("cricket.prepare.VERSION", "new-extraction-profile"),
            pytest.raises(RuntimeError, match="decode requested"),
        ):
            prepare(asset, host="unused", folder=tmp_path, audio=audio)
