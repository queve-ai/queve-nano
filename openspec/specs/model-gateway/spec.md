# model-gateway Specification

## Purpose

The single entry to every model: it authenticates each request, sends it to an
engine and records its spend, without keeping its content.

## Requirements

### Requirement: Single OpenAI-compatible API

The platform SHALL serve an OpenAI-compatible API under the `/v1` path of its base
URL, and every use of a model SHALL need a gateway key.

#### Scenario: Request with a key

- **WHEN** a client sends a chat completion to `/v1/chat/completions` with a valid key
- **THEN** the answer of the model is returned in the OpenAI format

#### Scenario: Request without a key

- **WHEN** a client sends a request without a valid key
- **THEN** the response is 401

### Requirement: Private administration API

The administration API of the gateway MUST NOT be reachable through the public
entry point, and neither MUST the paths of its API that store content (files,
memory, conversations).

#### Scenario: Administration path

- **WHEN** a client requests one of those paths through the entry point, even with the
  administrator's key
- **THEN** the response is 404

### Requirement: Usage log

The gateway SHALL record for each request who made it, the requested model, the
deployment that served it and its cost.

#### Scenario: Spend of a request

- **WHEN** a request is answered
- **THEN** the usage log has a record with the key, the model, the deployment, the
  number of tokens and a cost greater than zero

### Requirement: No stored content

The platform MUST NOT store the content of prompts or responses in its databases,
its cache or its logs, whether the request succeeds or fails.

#### Scenario: Search for the text of a request

- **WHEN** a request that succeeds and another that fails are sent with a unique text
- **THEN** that text is not in PostgreSQL, in Redis or in the logs of any service
