## ADDED Requirements

### Requirement: A model that comes back

When all the machines of a model are away or paused, the gateway SHALL answer that it is temporary, and when to try again.

#### Scenario: The only machine of a model is off

- **WHEN** somebody asks for a model whose only machine is off
- **THEN** the answer is an error 503 with `Retry-After`, and not that it is forbidden
