# deployment Specification

## Purpose

How a release is installed, configured and upgraded on a machine.

## Requirements

### Requirement: Compose file on Docker Hub

Every release SHALL publish its Compose file on Docker Hub, and the platform SHALL
start from it without any file of the repository.

#### Scenario: Deploy a release

- **WHEN** a person with only Docker creates the configuration and starts the
  published Compose file of a release
- **THEN** the platform starts with the images of that release

#### Scenario: File that cannot be published

- **WHEN** a change adds to the published Compose file something that would not work
  from the registry, such as a bind mount or a local file
- **THEN** continuous integration fails

### Requirement: Configuration at the first start

A command of the image SHALL create the configuration in a directory of the machine,
generating the secrets and saving the options that the person gives.

#### Scenario: First configuration

- **WHEN** a person runs the command in an empty directory with a base URL
- **THEN** the directory has a configuration file, readable only by its owner, with
  that base URL and new secrets

#### Scenario: Start without configuration

- **WHEN** the published Compose file starts in a directory without configuration
- **THEN** it fails and names the command to run

### Requirement: Trial by default

Without an identity provider, the configuration SHALL be a trial with test people and
a test model, and it MUST only listen on the machine itself.

#### Scenario: Trial open to the network

- **WHEN** a person asks for a trial that listens on another address
- **THEN** the configuration is not created

#### Scenario: Deployment for an organization

- **WHEN** a person gives the identity provider of the organization
- **THEN** the platform has neither the test people nor the test model

### Requirement: Persistent configuration

The configuration MUST persist on the machine, and starting or upgrading MUST NOT
change the values that already exist.

#### Scenario: Restart

- **WHEN** the platform is stopped and started again from the same directory
- **THEN** it has the same configuration and data

#### Scenario: Upgrade that needs a new secret

- **WHEN** a person runs the command of a newer release in a directory that already
  has a configuration
- **THEN** the missing values are added, and only the release changes
