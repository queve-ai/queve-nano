## ADDED Requirements

### Requirement: The administrators can use the console

The administrators SHALL be able to sign in to the console of the identity service, in the address that only listens on the machine itself. The public
address MUST NOT have their realm.

#### Scenario: Open the console

- **WHEN** an administrator opens the console on the machine of the platform
- **THEN** they sign in there, without going through the public address
