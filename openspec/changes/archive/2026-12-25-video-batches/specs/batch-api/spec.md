## ADDED Requirements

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
