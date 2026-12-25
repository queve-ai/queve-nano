## ADDED Requirements

### Requirement: Price of images and speech

The administrator SHALL be able to give a model of a node a price by image or by character. A media engine MUST NOT start
without a price.

#### Scenario: Model of images

- **WHEN** an administrator starts a model of images on a managed node with its price by image
- **THEN** a batch spends that price, with the part of the batches, for each image

#### Scenario: Without a price

- **WHEN** the order has no price
- **THEN** it fails, and says which options to use

#### Scenario: Batch that fills its engine

- **WHEN** the requests of a batch wait in an engine of images or speech
- **THEN** the batch goes on, because nobody else uses that engine
