"""The runner of the SDK of the types of job (queve_common.jobs): what it answers to each event of a job, with a
Distribution in memory; once per event."""

import random
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from queve_common import jobs
from queve_common.jobs import paragraphs


class Memory:
    """A Distribution in memory: one job, its parts and what is asked of it."""

    def __init__(self, parts=(), status="active"):
        self.job = SimpleNamespace(pk="job_1", status=status, results={})
        self.parts = {p.pk: p for p in parts}
        self.keys: set[str] = set()
        self.calls: list = []
        self.notified = None

    @contextmanager
    def locked(self, job_id):
        yield self.job if job_id == self.job.pk else None

    def first_answer(self, job, key):
        new = key not in self.keys
        self.keys.add(key)
        return new

    def part(self, job, part_id):
        return self.parts[part_id]

    def output(self, part):
        return part.output

    def state(self, job):
        return job.status

    def pending(self, job):
        return any(p.status in ("queued", "leased") for p in self.parts.values())

    def has_done(self, job):
        return any(p.status == "done" and not p.kind.endswith(".split") for p in self.parts.values())

    def add_parts(self, job, specs):
        self.calls.append(("add", [s.kind for s in specs]))
        for i, spec in enumerate(specs, start=len(self.parts) + 1):
            self.parts[i] = SimpleNamespace(pk=i, kind=spec.kind, status="queued", output=b"")

    def split_done(self, job):
        self.calls.append(("split_done",))

    def merging(self, job):
        job.status = "merging"
        self.calls.append(("merging",))

    def complete(self, job):
        job.status = "final"
        self.calls.append(("complete", dict(job.results)))

    def fail(self, job, message):
        job.status = "final"
        self.calls.append(("fail", message))

    def timed_out(self, job, delivered):
        self.calls.append(("timed_out", delivered))

    def notify(self, job, text):
        self.notified = text()


def part(pk, kind, status="done", output=b""):
    return SimpleNamespace(pk=pk, kind=kind, status=status, output=output)


class Lines(jobs.SplitMapMerge):
    """The self-test: the split gives a line per part; the merge, here."""

    def split(self, job, part, output):
        if output == b"no":
            raise jobs.Refused("no")
        return [jobs.PartSpec(kind="t.run", resource="cpu", input=line) for line in output.split()]

    def merge(self, job):
        job.results = {"txt": "done"}
        return None

    def outputs(self, job, kind=None):
        return []

    def notice(self, job):
        return "Hecho."


def event(memory, type_, part_id=None, key="e1"):
    jobs.handle(type_, {"job": "job_1", "type": "t", "part": part_id}, key, lambda name: Lines(), memory)


def test_a_split_gives_its_parts_and_the_last_part_merges_here():
    memory = Memory([part(1, "t.split", output=b"a b")])
    event(memory, jobs.PART_COMPLETED, 1)
    assert memory.calls == [("add", ["t.run", "t.run"]), ("split_done",)]
    memory.parts[2].status = "done"
    event(memory, jobs.PART_COMPLETED, 2, key="e2")
    assert memory.calls[-1] == ("add", ["t.run", "t.run"]) or memory.job.status == "active"   # one left
    memory.parts[3].status = "done"
    event(memory, jobs.PART_COMPLETED, 3, key="e3")
    assert memory.calls[-2:] == [("merging",), ("complete", {"txt": "done"})]


def test_the_same_event_twice_does_nothing_the_second_time():
    memory = Memory([part(1, "t.split", output=b"a b")])
    event(memory, jobs.PART_COMPLETED, 1)
    event(memory, jobs.PART_COMPLETED, 1)
    assert memory.calls == [("add", ["t.run", "t.run"]), ("split_done",)]


def test_a_rejected_request_fails_the_job():
    memory = Memory([part(1, "t.split", output=b"no")])
    event(memory, jobs.PART_COMPLETED, 1)
    assert memory.calls == [("fail", "no")]


def test_a_merge_that_cannot_be_done_fails_the_job():
    class Broken(Lines):
        def merge(self, job):
            raise OSError("disk")

    memory = Memory([part(1, "t.run")])
    jobs.handle(jobs.PART_COMPLETED, {"job": "job_1", "type": "t", "part": 1}, "e", lambda name: Broken(), memory)
    assert memory.calls == [("merging",), ("fail", "No se ha podido unir el resultado (OSError).")]


def test_a_merge_whose_service_does_not_answer_yet_is_tried_again():
    """Its service is starting (the services host: portal/jobs/services/service_types.py): the event fails, to be tried again, and the
    job does not fail; the same when it timed out."""
    class Starting(Lines):
        def merge(self, job):
            raise jobs.Unreached("the services host does not answer yet")

    memory = Memory([part(1, "t.run")])
    with pytest.raises(jobs.Unreached):
        jobs.handle(jobs.PART_COMPLETED, {"job": "job_1", "type": "t", "part": 1}, "e", lambda name: Starting(), memory)
    assert ("fail", "No se ha podido unir el resultado (Unreached).") not in memory.calls
    memory = Memory([part(1, "t.run")])
    with pytest.raises(jobs.Unreached):
        jobs.handle(jobs.JOB_TIMED_OUT, {"job": "job_1", "type": "t"}, "e", lambda name: Starting(), memory)
    assert not [c for c in memory.calls if c[0] == "timed_out"]


@pytest.mark.parametrize("status", ["cancelling", "final"])
def test_a_job_that_is_ending_is_not_merged(status):
    memory = Memory([part(1, "t.run")], status=status)
    event(memory, jobs.PART_COMPLETED, 1)
    assert memory.calls == []


def test_a_failed_part_or_nothing_to_run_merge_what_was_done():
    memory = Memory([part(1, "t.run"), part(2, "t.run", status="failed")])
    event(memory, jobs.PART_FAILED, 2)
    assert memory.calls[-1] == ("complete", {"txt": "done"})
    memory = Memory([], status="merging")
    event(memory, jobs.JOB_MERGING)
    assert memory.calls[-1] == ("complete", {"txt": "done"})


def test_a_job_that_timed_out_delivers_what_was_done_or_nothing():
    memory = Memory([part(1, "t.run")])
    event(memory, jobs.JOB_TIMED_OUT)
    assert memory.calls == [("timed_out", True)]
    memory = Memory([part(1, "t.split")])
    event(memory, jobs.JOB_TIMED_OUT)
    assert memory.calls == [("timed_out", False)]


def test_the_notice_is_the_one_of_its_type():
    memory = Memory()
    event(memory, jobs.JOB_FINISHED)
    assert memory.notified == "Hecho."


def test_the_patterns():
    class One(jobs.Single):
        def outputs(self, job, kind=None):
            return [(part(1, "t.run"), b"x")]

        def done(self, job, part, output):
            job.results = {"md": output}

    job = SimpleNamespace(results={})
    assert One().finish(job) is None and job.results == {"md": b"x"}
    assert (jobs.Single.pattern, jobs.MapMerge.pattern, jobs.SplitMapMerge.pattern) == (
        "single", "map-merge", "split-map-merge")
    assert set(jobs.PATTERNS) == {"single", "map-merge", "split-map-merge", "hooks"}


def test_the_paragraphs_of_a_speech_go_together_up_to_the_limit():
    assert paragraphs("Uno.\n\nDos\nlíneas.\n\n\n" + "a" * 90 + ".", 100) == ["Uno.\n\nDos líneas.", "a" * 90 + "."]
    assert paragraphs("Sí.", 3000) == ["Sí."] and paragraphs(" \n\n ", 3000) == []      # one word alone is read as it is


def test_no_piece_of_a_speech_is_left_with_a_word_or_two():
    """The voice makes sounds up with so little; what is beside it goes with it, in its order and within the limit."""
    limit, sentence = 200, "Una frase de las que hay. "                                     # of 26 characters
    last = paragraphs(sentence * 7 + "Y la última frase, larga.\n\nFin.", limit)
    assert last == [(sentence * 7).strip(), "Y la última frase, larga.\n\nFin."]
    cut = paragraphs(sentence * 7 + "Y esta es larga. Fin.", limit)
    assert cut[-1].endswith("Fin.") and len(cut[-1]) >= 20 and " ".join(cut) == sentence * 7 + "Y esta es larga. Fin."
    one = paragraphs("palabra " * 24 + "y fin.", limit)                                      # no sentence to move: its last words
    assert one[-1].endswith("palabra y fin.") and len(one[-1]) >= 20 and " ".join(one) == "palabra " * 24 + "y fin."
    title = paragraphs("Título\n\n" + sentence * 12, limit)
    assert title[0].startswith("Título\n\nUna frase") and all(len(p) <= limit for p in title)


def test_any_text_is_cut_whole_and_within_the_limit():
    dice = random.Random(27)
    for _ in range(2000):
        text = "".join(dice.choices(["Sí.", "palabra", " ", "\n\n", ". ", "a" * 30, "¿Y qué? ", "x" * 120], k=dice.randint(1, 60)))
        pieces = paragraphs(text, 100)
        assert "".join("".join(pieces).split()) == "".join(text.split()) and all(0 < len(p) <= 100 for p in pieces), text
