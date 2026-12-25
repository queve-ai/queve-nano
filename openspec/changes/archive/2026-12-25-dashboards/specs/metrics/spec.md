# metrics

## ADDED Requirements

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
