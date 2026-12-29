## ADDED Requirements

### Requirement: Requests for a model of another type

The gateway SHALL reject a request for a model whose declared type is not the one of its address, before the engine receives it, and SHALL say
the right address. A wrong request of a person MUST NOT leave the others without the model.

#### Scenario: Chat with a model of transcription

- **WHEN** a person asks a model of transcription for a chat, and another one asks it for a transcription just after
- **THEN** the first one receives a 400 with the address of the transcriptions, and the second one their transcription
