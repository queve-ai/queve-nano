## ADDED Requirements

### Requirement: Whose the spend is

Of which person a request is SHALL depend only on its key. The key of a service of the platform SHALL need to say who asks. Any other key without a person only spends from its project.

#### Scenario: Somebody says that they are another person

- **WHEN** a request says another person in its body, its headers or its metadata
- **THEN** it is ignored, and the spend is of the person of the key

#### Scenario: A service and a key

- **WHEN** a person reaches their limit in a project with a service, and then asks with their own key of that project
- **THEN** the request is rejected

#### Scenario: A service that does not say who asks

- **WHEN** a request with the key of a service does not say the person
- **THEN** it is rejected, and nothing is spent

#### Scenario: The key in another header

- **WHEN** the key of a person arrives in a header where their limit is not looked at
- **THEN** the request is rejected
