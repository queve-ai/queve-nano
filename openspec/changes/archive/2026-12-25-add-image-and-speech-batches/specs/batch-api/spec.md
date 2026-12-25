## ADDED Requirements

### Requirement: Batches of media

A batch SHALL be able to ask for images and speech, with the same files, budget, deadline and nodes as the others.

#### Scenario: Images

- **WHEN** an application creates a batch for `/v1/images/generations`
- **THEN** each result has the identifier of a file with its image

#### Scenario: Speech

- **WHEN** an application creates a batch for `/v1/audio/speech`
- **THEN** each result has the identifier of a file with its audio

#### Scenario: Outside a batch

- **WHEN** an application asks for an image without a batch
- **THEN** the entry point answers that it does not exist

### Requirement: Price of the media

The media SHALL be charged by image or by character, with the price of the batches.

#### Scenario: Batch of speech

- **WHEN** a batch turns a text into speech with a model that has a price by character
- **THEN** its owner spends that price for its characters, with the part of the batches

### Requirement: Files of media

The files that a batch produces SHALL be private to its owner and deleted with the batch. They SHALL not fill the disk.

#### Scenario: Expired

- **WHEN** the days of retention of a batch pass
- **THEN** its images, audios and videos are no longer on the machine

#### Scenario: File of another person

- **WHEN** somebody asks for a file that the batch of another person has made
- **THEN** the answer is that it does not exist

#### Scenario: Disk almost full

- **WHEN** there is almost no room on the disk
- **THEN** the batches that make files wait, and the others go on
