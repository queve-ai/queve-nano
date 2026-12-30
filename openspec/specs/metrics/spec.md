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

The metrics MUST NOT contain prompts, responses or anything that identifies a person, a key
or a project.

#### Scenario: Message in the chat

- **WHEN** a person sends a message in the chat
- **THEN** neither its text, their email nor their identifier appears in the metrics

### Requirement: Metrics of the nodes

The platform SHALL collect the metrics of the engines of the nodes, and the state of each node, without anybody
writing them in its configuration. The key of an engine MUST NOT leave the platform.

#### Scenario: New node

- **WHEN** a machine joins as a node
- **THEN** its metrics appear with the ones of the other engines, with the name of the node

#### Scenario: Node that leaves

- **WHEN** a node is paused or goes away
- **THEN** the metrics say it

### Requirement: Work that waits

The metrics SHALL say how many requests of batches wait for each model, how many are running and how many the platform allows at that moment, and MUST NOT
say whose they are.

#### Scenario: Batch in progress

- **WHEN** a batch has requests without an answer
- **THEN** the metrics have their number, with the name of the model

#### Scenario: Engine with a queue

- **WHEN** the batches of a model wait because its engine has a queue
- **THEN** the metrics say that 0 are allowed

### Requirement: Dashboards

The platform SHALL show its metrics in dashboards, at its own address and with the sign-in of the platform. Only
the roles `admin` and `viewer` SHALL see them, and neither can change them.

#### Scenario: Person with the role

- **WHEN** somebody with the role `viewer` opens the dashboards
- **THEN** they see the state and the usage of the gateway, the models, the engines, the nodes and the batches

#### Scenario: Person without the role

- **WHEN** somebody else signs in
- **THEN** they are rejected

### Requirement: Dashboards as files

The dashboards SHALL be files of the repository, and the service that shows them MUST NOT have data of its own.

#### Scenario: Restart

- **WHEN** the service is created again
- **THEN** it shows the same dashboards

### Requirement: Alerts

The platform SHALL send an alert to whoever the administrator chooses when a service does not answer, the disk is
almost full, the certificate is about to expire, many requests fail or a node goes away, and SHALL say when it is
solved. An alert MUST NOT have people, keys, projects or content.

#### Scenario: Service that stops

- **WHEN** a service does not answer for some minutes
- **THEN** the administrator receives an alert, and another one when it answers again

#### Scenario: Node that is not used on purpose

- **WHEN** a node is paused, out of its hours or taken by its owner
- **THEN** nobody receives an alert

#### Scenario: Nobody chosen

- **WHEN** the administrator has not chosen who receives them
- **THEN** the platform works, and the alerts are only in Grafana

### Requirement: Alert of the logs

If the platform keeps the logs, the administrators SHALL receive an alert when the service that keeps them does not answer.

#### Scenario: The disk was full

- **WHEN** the service of the logs stops and does not start again
- **THEN** the alert of the services that do not answer says it
