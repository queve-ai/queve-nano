## MODIFIED Requirements

### Requirement: Installation without questions

Everything that the installation asks SHALL also be a parameter.

#### Scenario: Without a terminal

- **WHEN** a program installs a production deployment with parameters, and without a terminal
- **THEN** it ends without asking anything, or fails naming the option that is missing

#### Scenario: Options that are already written

- **WHEN** a person installs in a directory that has a `.env` with only options, also `DEPLOYMENT`, and no platform
- **THEN** its options are used without asking anything, and what is missing is generated, or the message names it
