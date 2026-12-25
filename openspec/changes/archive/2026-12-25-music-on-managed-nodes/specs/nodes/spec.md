## ADDED Requirements

### Requirement: Engine of music on a node

The options of a song SHALL reach the engine of a node, and a pause SHALL wait for the song that it is making.

#### Scenario: Song with its length

- **WHEN** a batch asks for a song of 60 seconds with its lyrics, and a managed node makes it
- **THEN** the song has those lyrics, and lasts 60 seconds

#### Scenario: Change of the model

- **WHEN** the administrator chooses another model while the engine makes a song
- **THEN** the song ends before the engine stops
