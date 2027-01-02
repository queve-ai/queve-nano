"""The request of an image for its engine (queve_common.images): what queve offers of it, its limits and that doing it twice
changes nothing."""

from __future__ import annotations

import pytest

from queve_common.images import MAX_PROMPT, prepared
from queve_common.marking import label

ASKED = {"model": "image", "prompt": "un faro", "n": 1, "size": "512x512", "response_format": "b64_json"}


def test_what_queve_offers_goes_as_it_came():
    asked = {**ASKED, "seed": 7, "user": "u", label.FIELD: True}
    assert prepared(asked) is asked


def test_what_is_of_the_engine_does_not_reach_it():
    """The steps and the guidance are those of the model (distilled: 8 steps, without guidance, so that a negative prompt does
    nothing): LocalAI would take them from the request, any number of steps too."""
    assert prepared({**ASKED, "step": 500, "negative_prompt": "gente", "cfg_scale": 7, "quality": "hd",
                     "ref_images": ["http://10.0.0.1/"]}) == ASKED


@pytest.mark.parametrize("size", [None, "auto", ""])
def test_without_a_size_it_is_the_one_of_openai(size):
    """LocalAI would give 512x512."""
    assert prepared({**ASKED, "size": size})["size"] == "1024x1024"
    assert prepared({"model": "image", "prompt": "x"}) == {"model": "image", "prompt": "x", "size": "1024x1024"}


@pytest.mark.parametrize("size", ["64x64", "512x512", "832x1216", "1024x1024", "1360x768"])
def test_the_sizes_that_it_makes(size):
    assert prepared({**ASKED, "size": size})["size"] == size


@pytest.mark.parametrize("wrong, param", [
    ({"size": "1536x1024"}, "size"), ({"size": "4096x64"}, "size"), ({"size": "32x512"}, "size"), ({"size": "grande"}, "size"),
    ({"size": "512"}, "size"), ({"size": 512}, "size"), ({"size": "99999999999x1"}, "size"), ({"size": "５12x512"}, "size"),
    ({"prompt": ""}, "prompt"), ({"prompt": "  "}, "prompt"), ({"prompt": None}, "prompt"), ({"prompt": ["un faro"]}, "prompt"),
    ({"prompt": "a" * (MAX_PROMPT + 1)}, "prompt")])
def test_what_it_does_not_make_is_a_400_that_says_why(wrong, param):
    with pytest.raises(label.NotValid) as refused:
        prepared({**ASKED, **wrong})
    error = label.refusal(refused.value)["error"]
    assert error["param"] == param and param in error["message"] and error["type"] == "invalid_request_error"


def test_a_bar_does_not_cut_the_prompt():
    """LocalAI takes what follows a «|» as the negative prompt, which this model does not use: it would be lost."""
    once = prepared({**ASKED, "prompt": "un cartel: «Lunes | Martes»"})
    assert once["prompt"] == "un cartel: «Lunes / Martes»" and prepared(once) is once
