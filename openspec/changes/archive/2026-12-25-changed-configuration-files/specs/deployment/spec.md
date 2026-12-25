# deployment

## ADDED Requirements

### Requirement: Changed configuration files

A start SHALL apply the configuration files of the installed version, with the present options, to every service that
uses them. A service whose files have not changed SHALL NOT be created again because of them.

#### Scenario: Upgrade that only changes a file

- **WHEN** a new version changes a configuration file of a service, and nothing else of it
- **THEN** after the upgrade the service uses the new file

#### Scenario: Option that is only in a file

- **WHEN** an administrator changes the price of the model and starts the platform
- **THEN** the new price is applied
