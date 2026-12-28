## MODIFIED Requirements

### Requirement: One script for the deployment

Every release SHALL have a script that installs, starts, stops, upgrades and removes the
platform of that version, with only Docker and without any file of the repository.

#### Scenario: Install a release

- **WHEN** a person downloads the script of a release and installs
- **THEN** the platform starts with the images of that release, and its Compose file is in the
  directory

#### Scenario: Upgrade

- **WHEN** a person upgrades with the script
- **THEN** the Compose file and the script are the ones of the new version, and the
  configuration and the data stay

#### Scenario: Remove

- **WHEN** a person removes the platform without asking to delete the data
- **THEN** starting it again brings back the same data

#### Scenario: One command

- **WHEN** a person runs the command of the README in a terminal
- **THEN** the latest version is downloaded in a new directory, it asks what it needs, and it says how to enter when it ends

#### Scenario: One command over an installation

- **WHEN** a person runs that command where the platform is already installed
- **THEN** nothing changes, and the message says how to upgrade
