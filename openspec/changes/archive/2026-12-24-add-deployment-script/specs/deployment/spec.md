## REMOVED Requirements

### Requirement: Compose file on Docker Hub

**Reason**: Nobody could read or adjust it, and it needed a very recent version of Compose.
**Migration**: The script of the release writes the Compose file in the directory.

## ADDED Requirements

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

### Requirement: Documentation of each release

Every GitHub release SHALL link to the documentation of its version, whose commands install
that same version.

#### Scenario: Install an older version

- **WHEN** a person follows the documentation of a release that is not the latest
- **THEN** that version is installed

### Requirement: Optional chat

The deployment SHALL have the web chat unless the person leaves it out, and the rest of the
platform SHALL work without it.

#### Scenario: Without the chat

- **WHEN** a person installs without the chat
- **THEN** its services do not run, and the address of the platform opens the page of the
  projects

#### Scenario: Remove the chat and choose it again

- **WHEN** the chat is taken out of the configuration and later added
- **THEN** the conversations are still there

#### Scenario: Upgrade from a version that always had it

- **WHEN** a deployment of 0.2.0 is upgraded
- **THEN** it keeps the chat

## MODIFIED Requirements

### Requirement: Configuration at the first start

A command of the image SHALL create the configuration in a directory of the machine,
generating the secrets and saving the options that the person gives.

#### Scenario: First configuration

- **WHEN** a person runs the command in an empty directory with a base URL
- **THEN** the directory has a configuration file, readable only by its owner, with
  that base URL and new secrets

#### Scenario: Start without configuration

- **WHEN** a person starts the platform in a directory without configuration
- **THEN** it fails and names the command to run
