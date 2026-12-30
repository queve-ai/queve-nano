## ADDED Requirements

### Requirement: Cancel a change of engine

An administrator SHALL be able to cancel the change of an engine while its model is being downloaded, and the previous one SHALL go on.

#### Scenario: Ctrl+C during the download

- **WHEN** an administrator presses Ctrl+C while the new model is being downloaded
- **THEN** the command says that it is cancelled, nothing is left on the machine, and the previous model goes on
