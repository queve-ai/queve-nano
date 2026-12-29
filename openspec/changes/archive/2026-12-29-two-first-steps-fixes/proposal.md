# Options written before the installation, and keys of a project that does not exist

## Why

Two faults of 0.9.0, found by following the guide and by an application that uses the API:

- **A `.env` with only options is rejected.** The guide says to write the options in `.env` before installing. With `DEPLOYMENT` in it, the installer answers that the deployment is from a version
  before 0.8, because it looks for `DEPLOYMENT` without `DATABASES`, which nobody writes by hand.
- **A key of a project that does not exist is answered with a 503.** LiteLLM lets an administrator create it. `GET /api/v1/key` and `GET /api/v1/models` say that the gateway is busy, so a program
  tries again for ever with a key that is never going to be valid.

## What Changes

- An installation before 0.8 is recognised by its options **and** its secrets, that only the installer writes. With only options, it is a new installation; with only secrets, the development environment.
- Both paths answer 401 to a key whose project does not exist, as to any other that is not valid.

## Discarded

- **Answering 200 without a project**, as for a key without one: an application would take it as a key that is right, of nobody.

## Impact

Until this is released, write the options in the command of the installation instead of in `.env`.
