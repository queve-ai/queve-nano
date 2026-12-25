import base64
from collections import namedtuple
from typing import Any

import httpx2
import pytest

from nano import media

PNG, JPEG = b"\x89PNG\r\n\x1a\n rest", b"\xff\xd8\xff rest"


def answer(content: Any, status: int = 200) -> httpx2.Response:
    return httpx2.Response(status, json=content)


def images(*contents: bytes) -> dict[str, Any]:
    data = [{"b64_json": base64.b64encode(content).decode()} for content in contents]
    return {"created": 1, "data": data}


def test_each_image_is_a_file() -> None:
    body, files = media.read(media.IMAGES, "file-a-1", {}, answer(images(PNG, JPEG)))
    assert [file.name for file in files] == ["file-a-1-0.png", "file-a-1-1.jpg"]
    assert files[1].content == JPEG
    assert body["data"][0] == {
        "file_id": "file-a-1-0",
        "content_type": "image/png",
        "bytes": len(PNG),
    }


def test_images_stay_in_the_results_if_asked() -> None:
    request = {"response_format": "b64_json"}
    assert media.prepare(media.IMAGES, request) == request
    body, files = media.read(media.IMAGES, "file-a-1", request, answer(images(PNG)))
    assert body == images(PNG)
    assert not files


def test_speech() -> None:
    sound = httpx2.Response(200, content=b"sound", headers={"Content-Type": "audio/mpeg; a=b"})
    body, files = media.read(media.SPEECH, "file-a-1", {}, sound)
    assert body == {"file_id": "file-a-1-0", "content_type": "audio/mpeg", "bytes": 5}
    assert files[0].name == "file-a-1-0.mp3"


@pytest.mark.parametrize("endpoint", media.ENDPOINTS)
def test_an_error_is_not_a_file(endpoint: str) -> None:
    problem = {"error": {"message": "No"}}
    assert media.read(endpoint, "file-a-1", {}, answer(problem, 400)) == (problem, [])


def test_room_on_the_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    usage = namedtuple("usage", "free")
    for free, full in ((media.MIN_FREE - 1, True), (media.MIN_FREE, False)):
        monkeypatch.setattr(media.shutil, "disk_usage", lambda _, free=free: usage(free))
        assert media.is_full() is full
