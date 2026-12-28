## MODIFIED Requirements

### Requirement: Single command

The container image SHALL start the service of each part with one command, as an unprivileged user. The base SHALL find the
parts that are installed, and not have a list of them.

#### Scenario: Default command

- **WHEN** the image starts without arguments
- **THEN** it says which commands there are, with the ones of each part

#### Scenario: Service of a part

- **WHEN** the image starts with `serve` and the name of a part, such as `batches`
- **THEN** that part listens on port 8000 of the container, and does its periodic work

#### Scenario: Two containers of the same part

- **WHEN** a second container of a part starts, in an upgrade
- **THEN** it answers, and only does the periodic work when the first one ends
