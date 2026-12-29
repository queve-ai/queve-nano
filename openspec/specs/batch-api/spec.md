# batch-api Specification

## Purpose

How to send many requests that can wait, and what the platform guarantees.

## Requirements

### Requirement: Batches compatible with OpenAI

The API SHALL let an application upload a file with requests, create a batch, ask for its
status, cancel it and download its results, with the libraries of OpenAI.

#### Scenario: Complete batch

- **WHEN** an application uploads a file with requests to `llm-chat` and creates a batch
- **THEN** the batch is completed, and the results have the answer of each request with its
  identifier

#### Scenario: Wrong file

- **WHEN** the file has a line that is not a valid request
- **THEN** the batch fails, and says which line and why

#### Scenario: Error in one request

- **WHEN** the engine rejects one of the requests
- **THEN** the others continue, and that error is in the file of errors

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

### Requirement: It gives way

The requests of a batch SHALL have a lower priority than the flexible and the interactive
ones, and the platform SHALL limit how many it sends at the same time.

#### Scenario: Engine without room

- **WHEN** the engine answers that it has no room
- **THEN** the request is tried again later, and the application does nothing

### Requirement: It survives restarts

A batch SHALL continue after a restart of any part of the platform, without repeating the
requests whose result is stored.

#### Scenario: Restart halfway

- **WHEN** the platform restarts during a batch
- **THEN** the batch is completed, with one result for each request

### Requirement: Deadline and cancellation

A batch SHALL end at its deadline, or when it is cancelled, and SHALL deliver what was done.

#### Scenario: Deadline

- **WHEN** the deadline arrives and there are pending requests
- **THEN** the batch ends as expired, with the results that it has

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

### Requirement: Batches wait for the nodes

The requests of a batch SHALL wait while no node with its model can serve it, and MUST NOT be stored
as failed for that reason.

#### Scenario: Node paused during a batch

- **WHEN** the only node with the model of a batch is paused, and later resumed
- **THEN** the batch waits, and ends with all its requests answered

### Requirement: Batches wait for the people

A batch SHALL NOT send new requests at the hours that the administrator chooses, nor while all the engines of its
model have a queue that does not end with fewer requests of batches. The requests stay pending, and people are not held. If the queues are not known, the batch
goes on.

#### Scenario: Peak hours

- **WHEN** a batch is in progress at one of those hours
- **THEN** it sends nothing new, and goes on when they end

#### Scenario: Engine with a queue

- **WHEN** all the engines of a model have requests waiting for some seconds, or only once if they do not attend the interactive ones first
- **THEN** its batches send nothing new until one of them has none

### Requirement: Each model finds how many requests of batches it can take

The platform SHALL find, for each model and without any option, how many requests of batches can be running: more while all of them are and its
engines have no queue, and fewer when they have one. It SHALL never have more than the ones that the administrator allows for that model. With an
engine that does not attend the interactive requests first, or whose queue is not known, there SHALL only be a few, or half of the ones allowed.

#### Scenario: Large engine

- **WHEN** a long batch uses a model on an engine that can take 50 requests
- **THEN** in some seconds there are tens of them running, without leaving a queue in the engine

#### Scenario: Limit of a model

- **WHEN** an administrator allows 24 requests to a model
- **THEN** its batches never have more than 24 running

#### Scenario: Engine without priorities

- **WHEN** the model is on an engine that answers in order of arrival
- **THEN** its batches have 4 running, and the rest of the engine is for the people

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

### Requirement: Batches of video

A batch SHALL accept requests for `/v1/videos`, from a text or from an image, and give each video as a file.

#### Scenario: Video from a text

- **WHEN** the engine finishes the video of a request
- **THEN** its result has the identifier of the file, and the second of video costs the part of a batch

#### Scenario: Restart in the middle of a video

- **WHEN** the platform restarts while the engine makes a video
- **THEN** the batch goes on with the same video, without asking for it again

#### Scenario: Engine that lost the video

- **WHEN** the engine restarts and does not know the video
- **THEN** the batch asks for it again

#### Scenario: Video that cannot be made

- **WHEN** the engine says that it failed
- **THEN** its line goes to the file of errors, and the others go on

### Requirement: Music in the batches

A batch for `/v1/audio/speech` SHALL be able to make music, with its lyrics and the other options of the engine.

#### Scenario: Song with lyrics

- **WHEN** a request has its style in `input`, and the lyrics in `options`
- **THEN** the engine receives both, and the result has the identifier of the file of the song

#### Scenario: Field that names a file

- **WHEN** a request has a field that is not of OpenAI, nor one of `options`, `language` and `seed`
- **THEN** the engine does not receive it

#### Scenario: Price of a song

- **WHEN** the model has a price by the length of the music
- **THEN** the batch spends that price for the seconds of the song, with the part of the batches

### Requirement: Long answers

A request of a batch SHALL wait up to 6 hours for its answer, with the queue of the engine, and not the limit of the other
requests.

#### Scenario: Song that takes longer than an interactive request can

- **WHEN** the engine needs more than the limit of the interactive requests
- **THEN** the batch waits for it, and does not ask for it again
