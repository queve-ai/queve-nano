## MODIFIED Requirements

### Requirement: Generated secrets

The repository MUST NOT contain secrets, not even for development. The command
`nano init` SHALL generate them in an ignored file, and SHALL keep those that already
exist.

#### Scenario: Start without secrets

- **WHEN** the environment starts and the secrets have not been generated
- **THEN** Compose fails and names the command to run

#### Scenario: Run the script again

- **WHEN** the command runs and some secrets already exist
- **THEN** only the missing ones are added
