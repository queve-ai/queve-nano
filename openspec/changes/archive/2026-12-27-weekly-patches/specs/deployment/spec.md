## MODIFIED Requirements

### Requirement: Safe upgrades

An upgrade SHALL copy the databases before it changes anything, and SHALL keep the data. It SHALL
work from any release with the same minor version, or the previous one.

#### Scenario: Copy that fails

- **WHEN** the databases cannot be copied
- **THEN** the upgrade stops, and the platform keeps running as it was

#### Scenario: Previous release

- **WHEN** a deployment of the last release, or of the first one of the previous minor version, is upgraded, a trial
  too
- **THEN** its configuration, its conversations, its projects and its keys stay
