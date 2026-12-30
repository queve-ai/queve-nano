## ADDED Requirements

### Requirement: Download before the cut

When a managed node that is serving a model changes to another one, the platform SHALL download the new model before it stops the previous engine, if the new engine can download it apart.

#### Scenario: A large model

- **WHEN** an administrator changes the model of a node to one that is not on its machine
- **THEN** the previous one answers until the new one has been downloaded

#### Scenario: The download fails

- **WHEN** the new model cannot be downloaded
- **THEN** the previous one goes on, and the administrator reads why
