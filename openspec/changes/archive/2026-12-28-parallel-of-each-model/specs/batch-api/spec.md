## ADDED Requirements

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
