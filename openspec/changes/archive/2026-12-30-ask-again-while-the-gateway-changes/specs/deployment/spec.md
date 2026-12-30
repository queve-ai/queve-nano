## ADDED Requirements

### Requirement: Requests while the gateway is replaced

The entry SHALL ask again when the gateway that is being replaced cuts a request that only reads. It MUST NOT repeat a request that sends something and that had already arrived.

#### Scenario: The list of models

- **WHEN** the gateway cuts a request for the list of models because it is leaving
- **THEN** the user receives the list

#### Scenario: A question to a model

- **WHEN** the gateway cuts a question to a model that had already arrived
- **THEN** the user receives an error, and the question is not sent twice
