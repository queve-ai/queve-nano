## ADDED Requirements

### Requirement: Size of a request

The entry SHALL reject a request that is too large for the gateway to read it in memory, before it arrives to it, also if its
key is not valid. What is rejected SHALL NOT take memory of the gateway, nor make the others wait.

#### Scenario: Too large

- **WHEN** somebody sends a request of 51 MB to a model, with a key or without it
- **THEN** the answer is 413, and the gateway does not receive it

#### Scenario: A chat with images

- **WHEN** a chat has several images, and the request has less than 50 MB
- **THEN** it arrives to the gateway
