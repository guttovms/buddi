from collections.abc import Iterator
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import av
import numpy as np
import pytest

from ditou.listening import LONGEST, SAMPLE_RATE, Problem, Unusable, Whisper, decode, load


def recording(container: str = "webm", codec: str = "libopus", seconds: float = 1) -> bytes:
    file = BytesIO()
    with av.open(file, "w", format=container) as output:
        stream = output.add_stream(codec, rate=48_000, layout="mono")
        assert isinstance(stream, av.AudioStream)
        samples = np.zeros((1, int(seconds * 48_000)), dtype=np.float32)
        frame = av.AudioFrame.from_ndarray(samples, format="flt", layout="mono")
        frame.sample_rate = 48_000
        output.mux([*stream.encode(frame), *stream.encode(None)])
    return file.getvalue()


def picture() -> bytes:
    file = BytesIO()
    with av.open(file, "w", format="matroska") as output:
        stream = output.add_stream("mpeg4", rate=1, width=16, height=16, pix_fmt="yuv420p")
        frame = av.VideoFrame.from_ndarray(np.zeros((16, 16, 3), dtype=np.uint8), format="rgb24")
        output.mux([*stream.encode(frame), *stream.encode(None)])
    return file.getvalue()


@pytest.mark.parametrize(("container", "codec"), [("webm", "libopus"), ("ogg", "libopus"), ("mp4", "aac")])
def test_reads_what_browsers_record(container: str, codec: str) -> None:
    sound = decode(recording(container, codec))

    assert sound.dtype == np.float32
    assert len(sound) / SAMPLE_RATE == pytest.approx(1, abs=0.1)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"#EXTM3U\n#EXTINF:10,\nfile:///etc/hosts\n",
        recording()[:40],
        recording("wav", "pcm_s16le"),
        picture(),
    ],
    ids=["empty", "playlist", "cut", "other format", "without sound"],
)
def test_refuses_what_is_not_a_recording(content: bytes) -> None:
    with pytest.raises(Unusable) as refused:
        decode(content)
    assert refused.value.problem is Problem.UNREADABLE


def test_refuses_a_long_recording() -> None:
    with pytest.raises(Unusable) as refused:
        decode(recording(seconds=LONGEST + 1))
    assert refused.value.problem is Problem.TOO_LONG


class Model:
    def __init__(self, *texts: str) -> None:
        self.texts = texts

    def transcribe(self, *_: Any, **options: Any) -> tuple[Iterator[SimpleNamespace], None]:
        assert options == {"language": "pt", "vad_filter": True}
        return (SimpleNamespace(text=text) for text in self.texts), None


def test_joins_the_segments() -> None:
    assert Whisper(Model(" Parede,", " 80 metros.")).transcribe(recording()) == "Parede, 80 metros."


def test_silence_is_not_a_speech() -> None:
    with pytest.raises(Unusable) as refused:
        Whisper(Model()).transcribe(recording())
    assert refused.value.problem is Problem.SILENT


def test_without_the_model_there_is_no_listener(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr("huggingface_hub.constants.HF_HUB_CACHE", str(tmp_path))

    assert load("small") is None
