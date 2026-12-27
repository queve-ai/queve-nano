## ADDED Requirements

### Requirement: Memory of a trial

The engine of a trial SHALL NOT reserve memory for the longest conversation in each of its places.

#### Scenario: Machine with little memory

- **WHEN** a trial is installed on a machine with the free memory that the guide asks for
- **THEN** it starts, and answers several people at the same time
