## ADDED Requirements

### Requirement: The same error in every address

The gateway SHALL answer in the same way in all its addresses that a model is away, or that another platform rejects the key of this one.

#### Scenario: An image of a model whose machine is off

- **WHEN** somebody asks for an image, a recording or a transcription, and the only machine of the model is off
- **THEN** the answer is an error 503, as in the chat
