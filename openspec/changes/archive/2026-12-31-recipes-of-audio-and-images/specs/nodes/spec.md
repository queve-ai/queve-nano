## ADDED Requirements

### Requirement: Recipes of every engine

A published recipe SHALL start with any engine that the platform has, always with the same files. What cannot be started yet MUST NOT be offered, and the platform SHALL say why.

#### Scenario: A model of speech

- **WHEN** an administrator gives the address of a recipe of audio.cpp
- **THEN** the machine downloads the file of the recipe, checks it, and starts the engine with its options

#### Scenario: A model of several files

- **WHEN** a recipe of stable-diffusion.cpp has a model, an encoder of texts and a decoder of images
- **THEN** each one arrives at its option

#### Scenario: A video

- **WHEN** a recipe makes videos with stable-diffusion.cpp
- **THEN** it is not in the list for a machine, and its address is rejected with the reason

#### Scenario: Two models

- **WHEN** a recipe has a draft model
- **THEN** the engine uses the version that the recipe says, and not the last one
