## ADDED Requirements

### Requirement: Alert of the logs

If the platform keeps the logs, the administrators SHALL receive an alert when the service that keeps them does not answer.

#### Scenario: The disk was full

- **WHEN** the service of the logs stops and does not start again
- **THEN** the alert of the services that do not answer says it
