## MODIFIED Requirements

### Requirement: Upgrade without interruptions

While the platform is upgraded or its options change, people SHALL be able to go on using the gateway, the chat, the
pages and the sign-in, and the answers in progress SHALL end. What there is only one of MAY stop for some seconds, and
only if it changes.

#### Scenario: Long answer during an upgrade

- **WHEN** an application is receiving an answer and the gateway is replaced
- **THEN** it receives the whole answer, and the new requests go to the new version

#### Scenario: New version that does not work

- **WHEN** the new container of a service does not become healthy
- **THEN** the upgrade stops with an error, and the previous one goes on answering
- **AND** the administrator sees the last messages of the new one, and how to go back

#### Scenario: Upgrade with the certificate of the organization

- **WHEN** a platform with the certificate of the organization is upgraded or started again
- **THEN** the services are replaced one after another, and the entry the last one
- **AND** the entry only changes if its files or the certificate have changed
