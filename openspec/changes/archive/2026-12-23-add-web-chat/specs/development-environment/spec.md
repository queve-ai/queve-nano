## ADDED Requirements

### Requirement: HTTPS entry point

The development environment SHALL offer the platform over HTTPS, and without TLS it
MUST only offer the API and the health check.

#### Scenario: Page without TLS

- **WHEN** a client requests the chat or the sign-in pages from the port without TLS
- **THEN** the response is 404
