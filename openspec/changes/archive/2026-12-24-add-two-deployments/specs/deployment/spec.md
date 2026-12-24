## ADDED Requirements

### Requirement: Trial with examples

A trial SHALL have, from the first start and without any other step, example people, example
projects, and a model that answers. It MUST only listen on the machine itself.

#### Scenario: First minutes

- **WHEN** a person installs a trial and signs in with an example account
- **THEN** they see a project that they own and another one of which they are a member, and
  they can chat

#### Scenario: Machine with a GPU

- **WHEN** a trial is installed on a machine whose GPU can be used from Docker
- **THEN** the model runs on it

### Requirement: Production without examples

A production deployment SHALL NOT have example people, projects or models.

#### Scenario: New installation

- **WHEN** a production deployment starts for the first time
- **THEN** there are no people, projects or models in it

### Requirement: Certificate

The deployment SHALL use a certificate of its own, one that the organization provides, or one
from Let's Encrypt.

#### Scenario: Certificate of the organization

- **WHEN** the certificate and its key are in the directory of the configuration
- **THEN** browsers receive that certificate

### Requirement: Only what is needed

Only the services that the configuration needs SHALL run.

#### Scenario: Neither chat nor engine

- **WHEN** the configuration has neither the chat nor an engine on the machine
- **THEN** neither they nor their databases run

### Requirement: Essential options

The configuration file SHALL start with the options that people change, each one explained,
apart from the generated values. Changing one and starting again SHALL apply it.

#### Scenario: New address

- **WHEN** a person changes the address in the configuration and starts the platform again
- **THEN** people can sign in at the new address, and their data stays

#### Scenario: Value that is not valid

- **WHEN** an option has a value that is not valid
- **THEN** the platform is not changed, and the message names the option

### Requirement: Installation without questions

Everything that the installation asks SHALL also be a parameter.

#### Scenario: Without a terminal

- **WHEN** a program installs a production deployment with parameters, and without a terminal
- **THEN** it ends without asking anything, or fails naming the option that is missing

### Requirement: Safe upgrades

An upgrade SHALL copy the databases before it changes anything, and SHALL keep the data of the
previous release.

#### Scenario: Copy that fails

- **WHEN** the databases cannot be copied
- **THEN** the upgrade stops, and the platform keeps running as it was

### Requirement: Way back

A person SHALL be able to go back to any of the copies, with its data, its configuration and its
version.

#### Scenario: Upgrade that went wrong

- **WHEN** a person restores the copy that an upgrade made
- **THEN** the previous version runs, with the conversations, projects and keys of that moment
