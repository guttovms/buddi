"""Turns a recording into text on this machine, so the voice of a person never leaves it."""

from enum import StrEnum
from io import BytesIO
from itertools import chain
from typing import Protocol

import av
import numpy as np
from faster_whisper import WhisperModel, download_model
from huggingface_hub.errors import LocalEntryNotFoundError
from numpy.typing import NDArray

from buddi.settings import Settings

SAMPLE_RATE = 16_000
LONGEST = 120
# What browsers record. FFmpeg would accept any format, including some that open other files.
FORMATS = ((0, b"\x1aE\xdf\xa3", "matroska"), (0, b"OggS", "ogg"), (4, b"ftyp", "mp4"))


class Problem(StrEnum):
    SILENT = "silent"
    TOO_LONG = "too_long"
    UNREADABLE = "unreadable"


class Unusable(Exception):
    def __init__(self, problem: Problem) -> None:
        super().__init__(problem)
        self.problem = problem


class Listener(Protocol):
    def transcribe(self, recording: bytes) -> str: ...


def decode(recording: bytes) -> NDArray[np.float32]:
    kind = next((name for at, mark, name in FORMATS if recording[at:].startswith(mark)), None)
    if kind is None:
        raise Unusable(Problem.UNREADABLE)
    resampler = av.AudioResampler("flt", "mono", SAMPLE_RATE)
    pieces: list[NDArray[np.float32]] = []
    length = 0
    try:
        with av.open(BytesIO(recording), "r", format=kind) as container:
            if not container.streams.audio:
                raise Unusable(Problem.UNREADABLE)
            for frame in chain(container.decode(audio=0), [None]):
                for piece in resampler.resample(frame):
                    pieces.append(piece.to_ndarray()[0])
                    length += piece.samples
                if length > LONGEST * SAMPLE_RATE:
                    raise Unusable(Problem.TOO_LONG)
    except av.FFmpegError:
        raise Unusable(Problem.UNREADABLE) from None
    if not length:
        raise Unusable(Problem.SILENT)
    return np.concatenate(pieces)


class Whisper:
    def __init__(self, model: WhisperModel) -> None:
        self.model = model

    def transcribe(self, recording: bytes) -> str:
        segments, _ = self.model.transcribe(decode(recording), language="pt", vad_filter=True)
        text = " ".join(segment.text.strip() for segment in segments)
        if not text:
            raise Unusable(Problem.SILENT)
        return text


def load(name: str) -> Listener | None:
    try:
        return Whisper(WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True))
    except LocalEntryNotFoundError:
        return None


if __name__ == "__main__":
    print(download_model(Settings().speech_model))  # type: ignore[call-arg]
