## ADDED Requirements

### Requirement: No internal addresses

The answers of the public API MUST NOT reveal the address of the engines.

#### Scenario: Headers of an answer

- **WHEN** an application receives an answer from a model
- **THEN** no header has the address of the engine
