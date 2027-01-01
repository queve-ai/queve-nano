"""The calibration of a load (docs/design/runner-placement.md, 3): what a model with its engine and its options
does on one machine, measured before queve gives it work. The runner uses it (worker/agent/runner/calibrate.py) with the
engine of the load; the tests, with the doubles of the models. Standard library only.

- procedure   the tests in their order, stopping at the first that fails: the GPU clean, the start with the peak of memory,
              the KV cache, the smoke test and the ladder; whole, or only confirming what is known; and the stability,
              hours of mixed load, which is an acceptance apart. Bounded in time, and it leaves the GPU clean if it fails
- ladder      steps of so many generations at a time without pauses, until one no longer meets the SLO
- smoke       a right answer, a JSON that holds with its schema and a tool call, not only a health check
- engine      what the engine says of itself: its context and the tokens of its KV cache
- client      a request in a stream, with its times
- paths       apart from the calibration: the same engine asked by two ways, the tunnel and a port, to compare them (R11)

The tools are those of the study of models on GPUs of December 2026, made again here without its dependencies; the measures
have its schema (config/compute/known/README.md), so that one of queve and one of the study compare as they are."""

from .ladder import Slo
from .procedure import Failed, Sample, Spec, run

__all__ = ["Failed", "Sample", "Slo", "Spec", "run"]
