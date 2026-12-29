## ADDED Requirements

### Requirement: Machine without IPv6

The platform SHALL start on a machine that has IPv6 disabled.

#### Scenario: IPv6 disabled in the kernel

- **WHEN** the platform is installed on a machine without IPv6
- **THEN** every service listens on IPv4, and the installation ends well
