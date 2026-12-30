# deployment

## ADDED Requirements

### Requirement: Nobody loses a question

The gateway that is being replaced SHALL answer every request that has arrived to it, also with several processes, and the next ones SHALL go to the new one. No question SHALL be sent twice.

#### Scenario: Many users during an upgrade

- **WHEN** the gateway is replaced while many users ask models without stopping
- **THEN** all of them receive their answer

#### Scenario: Several processes and a long answer

- **WHEN** a gateway with several processes leaves while it writes a long answer
- **THEN** the new requests do not wait for that answer to end
