# Search in the logs of every service

## Why

To solve a problem, the administrator looks at the logs of each service, one by one, and an upgrade loses them
when it creates the containers again.

## What Changes

- With `LOGS=yes`, VictoriaLogs keeps the logs of every service of the platform for 30 days, and has a page to
  search in them. It is optional, and by default it is not there.
- Docker sends them, with its syslog driver: nothing else reads its socket.
- It only listens on the machine, because it has no users and the logs have names and emails.
- GlitchTip leaves the requirements: it adds a service and a database, and only sees the programs that have its
  client.

Issue: #182. Last part of OPS-02.

## Alternatives

- Loki with Alloy: two services, twice the memory, and access to the socket of Docker. In Grafana, a `viewer` could
  read the logs, because its open-source edition has no permissions for each source.

## Capabilities

### Modified Capabilities

- `deployment`: the logs in one place.

## Impact

None without the option. With it, the services start again.
