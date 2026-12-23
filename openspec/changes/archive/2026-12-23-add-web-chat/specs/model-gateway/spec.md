## MODIFIED Requirements

### Requirement: Private administration API

The administration API of the gateway MUST NOT be reachable through the public
entry point, and neither MUST the paths of its API that store content (files,
memory, conversations).

#### Scenario: Administration path

- **WHEN** a client requests one of those paths through the entry point, even with the
  administrator's key
- **THEN** the gateway does not receive the request: the response is 404 or the page
  of the chat
