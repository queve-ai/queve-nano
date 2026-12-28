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

### Requirement: Documentation of each release

Every GitHub release SHALL link to the documentation of its version, whose commands install
that same version.

#### Scenario: Install an older version

- **WHEN** a person follows the documentation of a release that is not the latest
- **THEN** that version is installed

#### Scenario: Page that has changed after the release

- **WHEN** a person reads in `main` a page of the documentation that is not the one of the latest release
- **THEN** the page says so, with a link to the released documentation

#### Scenario: Documentation of a release

- **WHEN** a person reads the documentation of a release
- **THEN** no page says that it may describe changes that are not released
