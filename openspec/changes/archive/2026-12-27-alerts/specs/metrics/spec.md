## ADDED Requirements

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
