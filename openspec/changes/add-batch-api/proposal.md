# Batch API

## Why

Evaluating a model or labelling a collection means thousands of requests that nobody is
waiting for. Today each application has to send them one by one, retry them and stay
running, and they compete with the people who are chatting.

## What Changes

- The API has files and batches, compatible with OpenAI's: upload a file with the requests,
  create the batch, ask for its status and download the results.
- The platform sends the requests with the lowest priority, retries them and survives
  restarts.
- They use the normal names of the models, are charged to whoever created the batch, and
  cost a configurable part of the normal price (`BATCH_PRICE`, 25 % by default).

Requirements: DEF-01, DEF-02, DEF-04, DEF-05, DEF-07, DEF-08. Issue: #56.

Configuration was not enough: LiteLLM only forwards batches to a provider that has that
API, and the engines of the platform do not.

Out of scope: transcription, speech, video and documents (DEF-03, ENG-06); notices by
webhook or email; and holding the batches at peak hours, which the design leaves prepared.

## Capabilities

### New Capabilities

- `batch-api`: how to send many requests that can wait, and what the platform guarantees.

### Modified Capabilities

- `service-classes`: the class `batch`, only for the requests of a batch.

## Impact

- New modules in `src/nano`, a new service, `batch`, with the same image, and a database in
  the PostgreSQL that is already there.
- Celery, Valkey and MinIO leave the requirements of this milestone.
- `nano init` generates two more secrets. An existing deployment gets them when upgrading.
