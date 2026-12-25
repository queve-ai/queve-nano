## ADDED Requirements

### Requirement: Files as an input

A request of a batch SHALL be able to use files that its owner uploaded before, or that another of their batches made.

#### Scenario: Recording to transcribe

- **WHEN** a request for `/v1/audio/transcriptions` has the identifier of an uploaded recording
- **THEN** its result has the text

#### Scenario: Image to change

- **WHEN** a request for `/v1/images/edits` has the identifier of an image that a batch has made
- **THEN** its result has the identifier of the new image

#### Scenario: Input of another person

- **WHEN** a request has the identifier of a file of another person
- **THEN** it fails as if the file did not exist, without a charge, and the others go on

### Requirement: Short transcriptions without a batch

The entry point SHALL offer `/v1/audio/transcriptions` directly, with a limit of size, and with the price of its class by
second of audio.

#### Scenario: Short recording

- **WHEN** an application sends a recording of some seconds
- **THEN** it receives the text in the answer

#### Scenario: Recording that is too large

- **WHEN** it has more than 25 MB
- **THEN** it is rejected, and it can go in a batch
