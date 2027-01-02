import json

import pytest
from nano_batches.batch_file import ENDPOINTS, TYPES, parse

ENDPOINT = "/v1/chat/completions"


def line(name="a", model="llm-chat", **changes):
    body = {"model": model, "messages": [{"role": "user", "content": "secret text"}]}
    return json.dumps(
        {"custom_id": name, "method": "POST", "url": ENDPOINT, "body": body, **changes}
    )


def test_reads_the_requests():
    content = f"\ufeff{line('a')}\r\n\n{line('b')}\n".encode()
    requests, errors = parse(content, ENDPOINT, 10)
    assert errors == []
    assert [(request.line, request.custom_id) for request in requests] == [(1, "a"), (3, "b")]


@pytest.mark.parametrize(
    ("second", "code"),
    [
        ("secret text {", "invalid_json_line"),
        ("[]", "invalid_json_line"),
        (line("b", url="/v1/embeddings"), "invalid_json_line"),
        (line("b", method="GET"), "invalid_json_line"),
        (line(""), "invalid_json_line"),
        (line("b", body={"model": "llm-chat", "stream": True}), "invalid_json_line"),
        (line("a"), "duplicate_custom_id"),
        (line("b", model="other"), "mismatched_model"),
    ],
)
def test_says_which_line_is_wrong_without_quoting_it(second, code):
    requests, errors = parse(f"{line()}\n{second}".encode(), ENDPOINT, 10)
    assert requests == []
    assert [(error["code"], error["line"]) for error in errors] == [(code, 2)]
    assert "secret text" not in str(errors)


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", "empty_file"),
        (b"\xff\xfe", "invalid_file"),
        ("\n".join(line(str(number)) for number in range(11)).encode(), "too_many_requests"),
    ],
)
def test_rejects_the_whole_file(content, code):
    requests, errors = parse(content, ENDPOINT, 10)
    assert requests == []
    assert [error["code"] for error in errors] == [code]


def test_each_address_has_its_types():
    assert set(TYPES) == set(ENDPOINTS)
