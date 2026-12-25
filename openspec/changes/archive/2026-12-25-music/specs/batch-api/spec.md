## ADDED Requirements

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
