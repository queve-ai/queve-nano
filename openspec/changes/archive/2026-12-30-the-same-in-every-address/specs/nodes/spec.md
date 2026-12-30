## ADDED Requirements

### Requirement: The length of each model

The platform SHALL publish the longest conversation of each model of a node when its engine says it, also if another machine has the same model.

#### Scenario: Two machines with the same model

- **WHEN** a model is published before its engine has loaded it, and another machine already has the same model
- **THEN** its length is written when its engine says it
