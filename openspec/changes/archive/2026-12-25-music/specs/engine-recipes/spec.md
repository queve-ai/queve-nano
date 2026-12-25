## ADDED Requirements

### Requirement: Recipe for music

The repository SHALL have a recipe for an engine of music, that downloads its model. As the engine has no key, the recipe MUST NOT
listen anywhere until the administrator says the address.

#### Scenario: Music on a managed node

- **WHEN** an administrator chooses it for a managed node
- **THEN** its model can be used in the batches, and only the platform reaches it
