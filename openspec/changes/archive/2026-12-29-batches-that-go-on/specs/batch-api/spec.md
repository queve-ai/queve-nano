## MODIFIED Requirements

### Requirement: Charged to its owner

Each request of a batch SHALL be charged, at the batch price, to the key that created it, or to the one that its application has instead,
with its budget and its access to models. A batch that waits SHALL say why.

#### Scenario: Exhausted budget

- **WHEN** the budget is exhausted halfway
- **THEN** the batch says that it waits for it, and continues when the budget is renewed, if it has not expired

#### Scenario: Revoked key

- **WHEN** the key is revoked while the batch runs
- **THEN** no more requests are sent

#### Scenario: Key renewed by its application

- **WHEN** an application asks for another key of the same person and project, and the previous one ends
- **THEN** its batches go on with the new one, and what the engine was making is not asked for again

#### Scenario: All the requests rejected at once

- **WHEN** all the requests in progress are rejected at the same moment because of the key
- **THEN** the batch ends, instead of sending them again

### Requirement: Private and temporary content

Only the owner SHALL see their files and batches, and SHALL be able to delete them. The platform SHALL delete their content 7
days after the batch ends, and MUST NOT write it to the logs.

#### Scenario: Another person

- **WHEN** a person asks for the file or the batch of somebody else
- **THEN** the platform answers that it does not exist

#### Scenario: Expired content

- **WHEN** 7 days have passed since the batch ended
- **THEN** its files no longer exist

#### Scenario: Deleted by its owner

- **WHEN** the owner deletes a batch that has ended
- **THEN** its requests, its answers and what it made no longer exist

#### Scenario: Deleted while it runs

- **WHEN** the owner deletes a batch that has not ended
- **THEN** it is rejected, and says that it has to be cancelled first

### Requirement: Batches of media

A batch SHALL be able to ask for images and speech, with the same files, budget, deadline and nodes as the others. The entry point SHALL also offer
images and speech at once, unless the administrator has left the model only for batches.

#### Scenario: Images

- **WHEN** an application creates a batch for `/v1/images/generations`
- **THEN** each result has the identifier of a file with its image

#### Scenario: Speech

- **WHEN** an application creates a batch for `/v1/audio/speech`
- **THEN** each result has the identifier of a file with its audio

#### Scenario: At once

- **WHEN** an application asks for an image without a batch
- **THEN** it receives the image in the answer, at the normal price

#### Scenario: Model only for batches

- **WHEN** an application asks at once for a model that the administrator has left only for batches
- **THEN** it is rejected, and the message says where to ask for it
