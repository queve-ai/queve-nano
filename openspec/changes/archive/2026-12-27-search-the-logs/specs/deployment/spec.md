## ADDED Requirements

### Requirement: Logs in one place

The administrator SHALL be able to choose that the logs of every service of the platform are kept in one place, for
a configurable time, and to search in them. They MUST only be reachable from the machine itself.

#### Scenario: Search after an upgrade

- **WHEN** an upgrade creates a service again
- **THEN** what it wrote before is still found

#### Scenario: Store of logs that is stopped

- **WHEN** the store of logs does not run
- **THEN** the other services start and work
