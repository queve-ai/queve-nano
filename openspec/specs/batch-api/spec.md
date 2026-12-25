# batch-api Specification

## Purpose

How to send many requests that can wait, and what the platform guarantees.

## Requirements

### Requirement: Batches compatible with OpenAI

The API SHALL let an application upload a file with requests, create a batch, ask for its
status, cancel it and download its results, with the libraries of OpenAI.

#### Scenario: Complete batch

- **WHEN** an application uploads a file with requests to `llm-chat` and creates a batch
- **THEN** the batch is completed, and the results have the answer of each request with its
  identifier

#### Scenario: Wrong file

- **WHEN** the file has a line that is not a valid request
- **THEN** the batch fails, and says which line and why

#### Scenario: Error in one request

- **WHEN** the engine rejects one of the requests
- **THEN** the others continue, and that error is in the file of errors

### Requirement: Charged to its owner

Each request of a batch SHALL be charged, at the batch price, to the key that created it,
with its budget and its access to models.

#### Scenario: Exhausted budget

- **WHEN** the budget is exhausted halfway
- **THEN** the batch waits, and continues when the budget is renewed, if it has not expired

#### Scenario: Revoked key

- **WHEN** the key is revoked while the batch runs
- **THEN** no more requests are sent

### Requirement: It gives way

The requests of a batch SHALL have a lower priority than the flexible and the interactive
ones, and the platform SHALL limit how many it sends at the same time.

#### Scenario: Engine without room

- **WHEN** the engine answers that it has no room
- **THEN** the request is tried again later, and the application does nothing

### Requirement: It survives restarts

A batch SHALL continue after a restart of any part of the platform, without repeating the
requests whose result is stored.

#### Scenario: Restart halfway

- **WHEN** the platform restarts during a batch
- **THEN** the batch is completed, with one result for each request

### Requirement: Deadline and cancellation

A batch SHALL end at its deadline, or when it is cancelled, and SHALL deliver what was done.

#### Scenario: Deadline

- **WHEN** the deadline arrives and there are pending requests
- **THEN** the batch ends as expired, with the results that it has

### Requirement: Private and temporary content

Only the owner SHALL see their files and batches. The platform SHALL delete their content 7
days after the batch ends, and MUST NOT write it to the logs.

#### Scenario: Another person

- **WHEN** a person asks for the file or the batch of somebody else
- **THEN** the platform answers that it does not exist

#### Scenario: Expired content

- **WHEN** 7 days have passed since the batch ended
- **THEN** its files no longer exist

### Requirement: Batches wait for the nodes

The requests of a batch SHALL wait while no node with its model can serve it, and MUST NOT be stored
as failed for that reason.

#### Scenario: Node paused during a batch

- **WHEN** the only node with the model of a batch is paused, and later resumed
- **THEN** the batch waits, and ends with all its requests answered

### Requirement: Batches wait for the people

A batch SHALL NOT send new requests at the hours that the administrator chooses, nor while all the engines of its
model have a queue. The requests stay pending, and people are not held. If the queues are not known, the batch
goes on.

#### Scenario: Peak hours

- **WHEN** a batch is in progress at one of those hours
- **THEN** it sends nothing new, and goes on when they end

#### Scenario: Engine with a queue

- **WHEN** all the engines of a model have requests waiting
- **THEN** its batches send nothing new until one of them has none
