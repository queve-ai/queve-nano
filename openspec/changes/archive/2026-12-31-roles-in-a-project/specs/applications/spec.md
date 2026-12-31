## ADDED Requirements

### Requirement: Role of the person for an application

An application SHALL know which role the person has in each project that it receives. It MUST NOT receive a project where the person is a consumer who cannot have keys.

#### Scenario: A consumer without keys

- **WHEN** an application asks for the projects of somebody who is only a consumer in one, and its owners do not allow keys
- **THEN** that project is not in the list, and it cannot get a key there
