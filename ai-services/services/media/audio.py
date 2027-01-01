"""Duration of audio and video files, to check the limits and estimate the cost when a
transcription is queued (PyAV, which bundles the ffmpeg libraries)."""

from __future__ import annotations

from pathlib import Path

from .texts import t


class MediaError(Exception):
    pass


def audio_duration(path: Path) -> float:
    import av

    try:
        with av.open(str(path)) as container:
            streams = [s for s in container.streams if s.type == "audio"]
            if not streams:
                raise MediaError(t("The file has no audio."))
            if container.duration:
                return container.duration / 1_000_000
            stream = streams[0]
            if stream.duration and stream.time_base:
                return float(stream.duration * stream.time_base)
            # No duration in the headers: count the decoded frames' times.
            last = 0.0
            for packet in container.demux(stream):
                if packet.pts is not None and packet.time_base:
                    last = max(last, float((packet.pts + (packet.duration or 0)) * packet.time_base))
            if last <= 0:
                raise MediaError(t("The length of the audio could not be known."))
            return last
    except MediaError:
        raise
    except Exception as e:  # any file that ffmpeg cannot open
        raise MediaError(t("The file is not an audio or a video that can be read.")) from e
