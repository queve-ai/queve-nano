## ADDED Requirements

### Requirement: Limited logs

The logs of the services that stay running MUST have a limit of size, on the platform and on the nodes.

#### Scenario: Service that writes a lot

- **WHEN** a service has written more than the limit
- **THEN** the oldest part of its logs is deleted, and the service goes on
