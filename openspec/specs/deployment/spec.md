# deployment Specification

## Purpose

How a release is installed, configured and upgraded on a machine.

## Requirements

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

### Requirement: Trial with examples

A trial SHALL have, from the first start and without any other step, example people, example
projects, a model that answers, and a key of a project to use it. It MUST only listen on the machine itself. The
installation SHALL end with a command that uses that key, and that works as it is shown.

#### Scenario: First minutes

- **WHEN** a person installs a trial and signs in with an example account
- **THEN** they see a project that they own and another one of which they are a member, and
  they can chat

#### Scenario: Machine with a GPU

- **WHEN** a trial is installed on a machine whose GPU can be used from Docker
- **THEN** the model runs on it

#### Scenario: First request

- **WHEN** a person installs a trial of any edition and runs the command that the installation shows at the end
- **THEN** the model answers, without having created nor changed anything

#### Scenario: Dashboards of a trial

- **WHEN** a person opens the dashboards of a trial with accounts
- **THEN** the example administrator enters, and the example users do not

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

#### Scenario: Options that are already written

- **WHEN** a person installs in a directory that has a `.env` with only options, also `DEPLOYMENT`, and no platform
- **THEN** its options are used without asking anything, and what is missing is generated, or the message names it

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

### Requirement: Way back

A person SHALL be able to go back to any of the copies, with its data, its configuration and its
version.

#### Scenario: Upgrade that went wrong

- **WHEN** a person restores the copy that an upgrade made
- **THEN** the previous version runs, with the conversations, projects and keys of that moment

### Requirement: Deployment without the chat

The edition for people SHALL have the web chat unless the administrator turns it off, and the rest of the platform SHALL work
without it.

#### Scenario: Without the chat

- **WHEN** a person installs without the chat
- **THEN** its services do not run, and the address of the platform opens the page of the
  projects

#### Scenario: Remove the chat and choose it again

- **WHEN** the chat is taken out of the configuration and later added
- **THEN** the conversations are still there

#### Scenario: Delete all the data without the chat

- **WHEN** the administrator uninstalls and deletes the data, with the chat turned off
- **THEN** the conversations that were kept are also deleted

### Requirement: Changed configuration files

A start SHALL apply the configuration files of the installed version, with the present options, to every service that
uses them. A service whose files have not changed SHALL NOT be created again because of them.

#### Scenario: Upgrade that only changes a file

- **WHEN** a new version changes a configuration file of a service, and nothing else of it
- **THEN** after the upgrade the service uses the new file

#### Scenario: Option that is only in a file

- **WHEN** an administrator changes the price of the model and starts the platform
- **THEN** the new price is applied

### Requirement: Limited logs

The logs of the services that stay running MUST have a limit of size, on the platform and on the nodes.

#### Scenario: Service that writes a lot

- **WHEN** a service has written more than the limit
- **THEN** the oldest part of its logs is deleted, and the service goes on

### Requirement: Memory of a trial

The engine of a trial SHALL NOT reserve memory for the longest conversation in each of its places.

#### Scenario: Machine with little memory

- **WHEN** a trial is installed on a machine with the free memory that the guide asks for
- **THEN** it starts, and answers several people at the same time

### Requirement: Logs in one place

The administrator SHALL be able to choose that the logs of every service of the platform are kept in one place, for
a configurable time, and to search in them. They MUST only be reachable from the machine itself.

#### Scenario: Search after an upgrade

- **WHEN** an upgrade creates a service again
- **THEN** what it wrote before is still found

#### Scenario: Store of logs that is stopped

- **WHEN** the store of logs does not run
- **THEN** the other services start and work

### Requirement: Upgrade without interruptions

While the platform is upgraded or its options change, people SHALL be able to go on using the gateway, the chat, the
pages and the sign-in, and the answers in progress SHALL end. What there is only one of MAY stop for some seconds, and
only if it changes.

#### Scenario: Long answer during an upgrade

- **WHEN** an application is receiving an answer and the gateway is replaced
- **THEN** it receives the whole answer, and the new requests go to the new version

#### Scenario: New version that does not work

- **WHEN** the new container of a service does not become healthy
- **THEN** the upgrade stops with an error, and the previous one goes on answering
- **AND** the administrator sees the last messages of the new one, and how to go back

#### Scenario: Upgrade with the certificate of the organization

- **WHEN** a platform with the certificate of the organization is upgraded or started again
- **THEN** the services are replaced one after another, and the entry the last one
- **AND** the entry only changes if its files or the certificate have changed

### Requirement: Editions

An administrator SHALL choose one edition: only the API of the models, also the web pages, or also the services for people. Each
one has what the previous one has, and SHALL NOT need the larger ones. Everything that an edition has SHALL be on by default, in a
trial and in production, and an administrator SHALL be able to turn off each optional module.

#### Scenario: Only the models

- **WHEN** an administrator installs the edition `models-api`
- **THEN** neither the single sign-on, nor the web pages, nor the chat run
- **AND** they create projects and keys in LiteLLM, and people use the API with them

#### Scenario: Everything is on

- **WHEN** an administrator installs an edition for production, and does not turn off anything
- **THEN** it has the same modules as a trial of that edition

#### Scenario: A module is turned off

- **WHEN** an administrator turns off a module
- **THEN** neither it nor what depends on it runs, without changing any other option

#### Scenario: A copy of the project without the larger editions

- **WHEN** somebody removes the directories of the web and the services from the project
- **THEN** what is left is built and installed, and its unit tests pass
- **AND** only the editions that are left can be chosen

#### Scenario: An edition or a module changes later

- **WHEN** an administrator changes the edition or a module, and starts the platform again
- **THEN** the services of what changes start or stop, and the others go on
- **AND** the data is kept, for when it is chosen again

#### Scenario: A module that the edition does not have

- **WHEN** the chat is chosen, and the edition does not have it
- **THEN** it does not run, and it is there as soon as the edition has it

#### Scenario: Upgrade from 0.8, and back

- **WHEN** an administrator upgrades a deployment of 0.8, whose files were in the directory `layers`
- **THEN** the new files are in `editions`, and of `layers` only what somebody else wrote there is left
- **AND** the copy of the upgrade goes back to 0.8, with its data

### Requirement: Installation of another architecture

An upgrade from a version without editions SHALL stop before changing anything, and say that it has to be installed again.

#### Scenario: Upgrade from 0.7

- **WHEN** an administrator upgrades a deployment of 0.7
- **THEN** it goes on working as it was, and the error says what to do

### Requirement: Containers with few privileges

Every service SHALL run without the capabilities that it does not need and without being able to obtain others, and the databases SHALL NOT run as root at any moment. Only the entry,
to listen on port 443 and read the private key of the organization, and the service that creates the internal certificate, to give it to Keycloak, keep one or two.

#### Scenario: A new service

- **WHEN** a pull request adds a service with more privileges
- **THEN** the continuous integration rejects it

#### Scenario: The databases of an installation of 0.8

- **WHEN** an administrator upgrades it, or restores one of its copies
- **THEN** the databases start with their own user, and have the same data

### Requirement: Machine without IPv6

The platform SHALL start on a machine that has IPv6 disabled.

#### Scenario: IPv6 disabled in the kernel

- **WHEN** the platform is installed on a machine without IPv6
- **THEN** every service listens on IPv4, and the installation ends well

### Requirement: Requests while the gateway is replaced

The entry SHALL ask again when the gateway that is being replaced cuts a request that only reads. It MUST NOT repeat a request that sends something and that had already arrived.

#### Scenario: The list of models

- **WHEN** the gateway cuts a request for the list of models because it is leaving
- **THEN** the user receives the list

#### Scenario: A question to a model

- **WHEN** the gateway cuts a question to a model that had already arrived
- **THEN** the user receives an error, and the question is not sent twice

### Requirement: One change of the platform at a time

Only one command of the script SHALL install, start, stop, copy, restore, upgrade or remove a platform at a time. Another one MUST end without changing anything, and say why.

#### Scenario: Start during an upgrade

- **WHEN** a person starts the platform while it is being upgraded
- **THEN** the command ends at once and says it, and the upgrade goes on

### Requirement: Nothing left in Docker

Every volume of the platform SHALL have a name, so that deleting the data also deletes it, whatever the editions that there have been.

#### Scenario: Remove after changing the edition

- **WHEN** a person changes the edition, and removes the platform with its data
- **THEN** no volume of the platform is left in Docker

### Requirement: Nobody loses a question

The gateway that is being replaced SHALL answer every request that has arrived to it, also with several processes, and the next ones SHALL go to the new one. No question SHALL be sent twice.

#### Scenario: Many users during an upgrade

- **WHEN** the gateway is replaced while many users ask models without stopping
- **THEN** all of them receive their answer

#### Scenario: Several processes and a long answer

- **WHEN** a gateway with several processes leaves while it writes a long answer
- **THEN** the new requests do not wait for that answer to end
