## MODIFIED Requirements

### Requirement: Charged to its owner

Each request of a batch SHALL be charged, at the batch price, to the key that created it,
with its budget and its access to models.

#### Scenario: Exhausted budget

- **WHEN** the budget is exhausted halfway
- **THEN** the batch waits, and continues when the budget is renewed, if it has not expired

#### Scenario: Revoked key

- **WHEN** the key is revoked while the batch runs
- **THEN** no more requests are sent

#### Scenario: All the requests rejected at once

- **WHEN** all the requests in progress are rejected at the same moment because of the key
- **THEN** the batch ends, instead of sending them again
