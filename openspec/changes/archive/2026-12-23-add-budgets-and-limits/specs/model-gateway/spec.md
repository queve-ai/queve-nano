## ADDED Requirements

### Requirement: Budgets

The gateway SHALL check the budgets of the key and of its team before each request,
and SHALL reject the request with a clear error when either is exhausted.

#### Scenario: Exhausted budget

- **WHEN** a request arrives and the budget of its key or its team is exhausted
- **THEN** the response is 422, with the error type `budget_exceeded` and a message
  with the spend and the budget

#### Scenario: Redis is down

- **WHEN** Redis is not available
- **THEN** requests with an exhausted budget are still rejected, and the others are
  still served

### Requirement: Rate limits

The gateway SHALL limit the requests and the tokens per minute of a key and of a
team.

#### Scenario: Limit reached

- **WHEN** a key, or the keys of a team together, exceed their limit
- **THEN** the response is 429, and the `Retry-After` header says when to try again
