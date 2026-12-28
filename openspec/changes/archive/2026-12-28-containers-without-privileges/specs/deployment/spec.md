## ADDED Requirements

### Requirement: Containers with few privileges

Every service SHALL run without the capabilities that it does not need and without being able to obtain others, and the databases SHALL NOT run as root at any moment. Only the entry,
to listen on port 443 and read the private key of the organization, and the service that creates the internal certificate, to give it to Keycloak, keep one or two.

#### Scenario: A new service

- **WHEN** a pull request adds a service with more privileges
- **THEN** the continuous integration rejects it

#### Scenario: The databases of an installation of 0.8

- **WHEN** an administrator upgrades it, or restores one of its copies
- **THEN** the databases start with their own user, and have the same data
