## ADDED Requirements

### Requirement: Generated secrets

The repository MUST NOT contain secrets, not even for development. A script SHALL
generate them in an ignored file, and SHALL keep those that already exist.

#### Scenario: Start without secrets

- **WHEN** the environment starts and the secrets have not been generated
- **THEN** Compose fails and names the script to run

#### Scenario: Run the script again

- **WHEN** the script runs and some secrets already exist
- **THEN** only the missing ones are added

### Requirement: Pinned images

Every third-party image MUST be pinned by digest.

#### Scenario: Images in the Compose file

- **WHEN** the resolved Compose configuration is inspected
- **THEN** every image that is not built from the repository has a digest
