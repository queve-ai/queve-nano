## ADDED Requirements

### Requirement: Engine from a published recipe

An administrator SHALL be able to start the engine of a managed node with the address of a recipe that somebody publishes. The platform SHALL show what it is going to start and who publishes it, and SHALL ask before starting it. It MUST reject a recipe
without a fixed image and a fixed revision of the model, or of an engine that it does not know, and MUST NOT take from it the key, the port nor the name of the engine.

#### Scenario: A site that is not the known one

- **WHEN** the address is of another site
- **THEN** the platform warns, and starts it if the administrator accepts

#### Scenario: Another GPU

- **WHEN** the GPU of the machine is not the one of the recipe
- **THEN** the platform says in what they are different, and starts it if the administrator accepts

#### Scenario: A file that is not the one of the recipe

- **WHEN** a downloaded file does not have the sum that the recipe says
- **THEN** the engine does not start with it, and says it

### Requirement: Recipes for a machine

An administrator SHALL be able to see the published recipes for the GPU of a managed node, the recommended ones first.

#### Scenario: A GPU without recipes

- **WHEN** there is no recipe for that GPU
- **THEN** the platform shows the ones of its generation that fit in its memory, and says that they may not work
