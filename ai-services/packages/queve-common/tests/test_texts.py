import json

import pytest

from queve_common import texts


@pytest.fixture
def t(tmp_path):
    (tmp_path / "locale").mkdir()
    (tmp_path / "locale" / "es.json").write_text(json.dumps({"Hello, {0}.": "Hola, {0}.", "{0} of {1}": "de {1}, {0}", "Bye": "Adiós"}))
    return texts.texts_of(str(tmp_path / "views.py"))


def test_each_one_reads_their_language(t, monkeypatch):
    monkeypatch.delenv("QUEVE_LANGUAGE", raising=False)
    assert t("Hello, {0}.", "Ana") == "Hello, Ana."
    with texts.speaking("es"):
        assert (t("Hello, {0}.", "Ana"), t("{0} of {1}", 1, 3), t("Not translated {0}", 2)) == ("Hola, Ana.", "de 3, 1", "Not translated 2")
    assert t("Bye") == "Bye"


def test_out_of_a_request_it_is_that_of_the_installation(t, monkeypatch):
    monkeypatch.setenv("QUEVE_LANGUAGE", "es")
    assert t("Bye") == "Adiós"
    with texts.speaking("fr"):              # one that is not there
        assert t("Bye") == "Adiós"
    with texts.speaking("en"):
        assert t("Bye") == "Bye"


def test_a_value_with_braces_is_not_a_place(t):
    assert t("Hello, {0}.", "{1}").endswith("{1}.")


def test_a_constant_is_said_when_it_is_asked(t):
    ask = texts.constants(t, {"BYE": "Bye"})
    with texts.speaking("es"):
        assert ask("BYE") == "Adiós"
    with texts.speaking("en"):
        assert ask("BYE") == "Bye"
    with pytest.raises(AttributeError):
        ask("OTHER")
