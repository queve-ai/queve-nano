## ADDED Requirements

### Requirement: Only open source in the gateway

The gateway MUST NOT load the package `litellm-enterprise`, which its image has and whose licence is commercial, and everything that the platform offers SHALL work without it.

#### Scenario: The package is in the image

- **WHEN** the gateway starts, with an image that has the package
- **THEN** it is not loaded, and the budgets, the batches, the metrics and the administration work

#### Scenario: A new version of the gateway loads it in another way

- **WHEN** a pull request changes the version of LiteLLM, and the package can be loaded again
- **THEN** the continuous integration rejects it
