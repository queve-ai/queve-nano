## MODIFIED Requirements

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
