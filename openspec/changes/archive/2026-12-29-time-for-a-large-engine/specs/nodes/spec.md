## ADDED Requirements

### Requirement: Large engines

The first start of an engine SHALL NOT fail because its image is large or the disk of the machine is slow.

#### Scenario: Container that takes minutes

- **WHEN** Docker takes more than a minute to create the container of an engine
- **THEN** the engine starts, without repeating the command
