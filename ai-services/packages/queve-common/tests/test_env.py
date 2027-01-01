"""${VAR} and ${VAR:-default}, with one meaning for every piece."""

import pytest

from queve_common.env import expand

ENVIRON = {"SET": "value", "EMPTY": "", "lower": "low", "A_URL": "http://a:8000/v1"}


@pytest.mark.parametrize("text, expected", [
    ("${SET}", "value"), ("${SET:-other}", "value"), ("${EMPTY:-default}", "default"),
    ("${UNSET:-default}", "default"), ("${UNSET:-}", ""), ("a ${SET} b", "a value b"),
    ("${A_URL}|${B_URL:-http://b/v1}", "http://a:8000/v1|http://b/v1"), ("${lower}", "low"),
    ("${UNSET:-http://x:8000/v1}", "http://x:8000/v1"), ("no variables", "no variables"),
    # Neither ${VAR-default} nor $VAR, nor a name that Compose and the shell do not take.
    ("${UNSET-default}", "${UNSET-default}"), ("$SET", "$SET"), ("${1A}", "${1A}"),
])
def test_what_a_text_gives(text, expected):
    assert expand(text, ENVIRON) == expected
    assert expand(text, ENVIRON, strict=False) == expected


@pytest.mark.parametrize("text", ["${UNSET}", "${EMPTY}", "a ${SET} ${UNSET} b"])
def test_a_variable_without_a_value_nor_a_default_is_an_error_unless_it_is_not_strict(text):
    with pytest.raises(ValueError, match="is not set"):
        expand(text, ENVIRON)
    assert expand(text, ENVIRON, strict=False) == text.replace("${SET}", "value").replace("${UNSET}", "") \
        .replace("${EMPTY}", "")


def test_without_an_environment_it_reads_that_of_the_process_when_called(monkeypatch):
    monkeypatch.setenv("QUEVE_COMMON_TEST", "now")
    assert expand("${QUEVE_COMMON_TEST}") == "now"
    monkeypatch.delenv("QUEVE_COMMON_TEST")
    assert expand("${QUEVE_COMMON_TEST:-gone}") == "gone"
