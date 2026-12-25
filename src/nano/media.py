"""What a batch makes that is not text: images and audio, that are stored as files."""

import base64
import mimetypes
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2

IMAGES, SPEECH = "/v1/images/generations", "/v1/audio/speech"
ENDPOINTS = (IMAGES, SPEECH)
# On a volume, and not in PostgreSQL: the copies of the database would be too large.
DIRECTORY = Path("/media")
MIN_FREE = 2_000_000_000  # bytes that stay free on the disk, for the rest of the platform
KINDS = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp"}


@dataclass
class File:
    id: str
    name: str
    kind: str
    content: bytes = field(repr=False)

    def describe(self) -> dict[str, Any]:
        return {"file_id": self.id, "content_type": self.kind, "bytes": len(self.content)}


def is_full() -> bool:
    return shutil.disk_usage(DIRECTORY).free < MIN_FREE


def prepare(endpoint: str, body: dict[str, Any]) -> dict[str, Any]:
    """An address of the engine would be of no use to anybody: the content is asked for."""
    return {"response_format": "b64_json", **body} if endpoint == IMAGES else body


def make(prefix: str, number: int, kind: str, content: bytes) -> File:
    kind = kind.partition(";")[0].strip() or "application/octet-stream"
    ending = mimetypes.guess_extension(kind) or ".bin"
    return File(f"{prefix}-{number}", f"{prefix}-{number}{ending}", kind, content)


def take_images(prefix: str, answer: dict[str, Any]) -> tuple[dict[str, Any], list[File]]:
    """The answer with the name of a file in the place of each image, and those files."""
    files: list[File] = []
    images = []
    for image in answer.get("data") or []:
        text = image.get("b64_json")
        if not text:
            images.append(image)
            continue
        content = base64.b64decode(text)
        kind = next((kind for start, kind in KINDS.items() if content.startswith(start)), "")
        files.append(make(prefix, len(files), kind, content))
        rest = {name: value for name, value in image.items() if name != "b64_json"}
        images.append({**rest, **files[-1].describe()})
    return {**answer, "data": images}, files


def read(
    endpoint: str, prefix: str, request: dict[str, Any], answer: httpx2.Response
) -> tuple[Any, list[File]]:
    """What goes in the results, and the files that it names."""
    if endpoint == SPEECH and answer.is_success:
        file = make(prefix, 0, answer.headers.get("Content-Type", ""), answer.content)
        return file.describe(), [file]
    try:
        content = answer.json()
    except ValueError:
        return {"error": {"message": "The answer is not JSON."}}, []
    if endpoint == IMAGES and answer.is_success and "response_format" not in request:
        return take_images(prefix, content)
    return content, []
