## ADDED Requirements

### Requirement: What a node starts

A managed node SHALL start again the last engine that it could run. An engine whose image or model could not be downloaded MUST NOT be what it starts later.

#### Scenario: Stop and start after a failure

- **WHEN** the download of a new model fails, and later the node stops and starts
- **THEN** it starts the previous model
