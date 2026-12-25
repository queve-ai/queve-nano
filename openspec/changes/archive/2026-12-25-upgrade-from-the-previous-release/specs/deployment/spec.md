# deployment

## ADDED Requirements

### Requirement: Deployment without the chat

The deployment SHALL have the web chat unless the person leaves it out, and the rest of the
platform SHALL work without it.

#### Scenario: Without the chat

- **WHEN** a person installs without the chat
- **THEN** its services do not run, and the address of the platform opens the page of the
  projects

#### Scenario: Remove the chat and choose it again

- **WHEN** the chat is taken out of the configuration and later added
- **THEN** the conversations are still there

## MODIFIED Requirements

### Requirement: Safe upgrades

An upgrade SHALL copy the databases before it changes anything, and SHALL keep the data of the
previous release.

#### Scenario: Copy that fails

- **WHEN** the databases cannot be copied
- **THEN** the upgrade stops, and the platform keeps running as it was

#### Scenario: Previous release

- **WHEN** a deployment of the previous release is upgraded, a trial too
- **THEN** its configuration, its conversations, its projects and its keys stay

## REMOVED Requirements

### Requirement: Optional chat

**Reason**: one of its scenarios was only for 0.2.0.

**Migration**: the rest is in "Deployment without the chat".
