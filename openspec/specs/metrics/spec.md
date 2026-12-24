# metrics Specification

## Purpose

What the platform measures, who can see it and what it never contains.

## Requirements

### Requirement: Metrics of the gateway and the engines

The platform SHALL collect the metrics of the gateway and of its own engines, and SHALL
keep them for a configurable time.

#### Scenario: Request to a model

- **WHEN** an application makes a request to a model
- **THEN** the number of requests, the tokens and the duration appear in Prometheus

### Requirement: Private metrics

The metrics MUST NOT be reachable through the public entry point.

#### Scenario: Request from outside

- **WHEN** somebody asks for the metrics at the public address
- **THEN** they do not receive them

### Requirement: Metrics without personal content

The metrics MUST NOT contain prompts, responses or the identity of the people who chat.

#### Scenario: Message in the chat

- **WHEN** a person sends a message in the chat
- **THEN** neither its text nor their email appears in the metrics
