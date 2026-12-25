## ADDED Requirements

### Requirement: Batches of media

A batch SHALL be able to ask for images, speech, transcriptions, video and music, with the same files, budget,
deadline and nodes as the others.

#### Scenario: Images

- **WHEN** an application creates a batch for `/v1/images/generations`
- **THEN** each result has the identifier of a file with its image

#### Scenario: Recording to transcribe

- **WHEN** a request names a recording that its owner uploaded before
- **THEN** its result has the text

#### Scenario: File of another person

- **WHEN** a request names a file of another person
- **THEN** that request fails, as if the file did not exist

#### Scenario: Outside a batch

- **WHEN** an application asks for an image without a batch
- **THEN** the entry point answers that it does not exist

### Requirement: Price of the media

The media SHALL be charged by image, by character or by second, with the price of the batches.

#### Scenario: Batch of speech

- **WHEN** a batch turns a text into speech with a model that has a price by character
- **THEN** its owner spends that price for its characters, with the part of the batches

### Requirement: Files of media

The files that a batch produces SHALL be private to its owner, limited in size, and deleted with the batch.

#### Scenario: Expired

- **WHEN** the days of retention of a batch pass
- **THEN** its images, audios and videos are no longer on the machine

### Requirement: Work of many minutes

A request that takes many minutes SHALL not start again because the platform restarts.

#### Scenario: Restart during a video

- **WHEN** the platform restarts while an engine makes a video
- **THEN** the batch gets that video, and the engine made it only once
