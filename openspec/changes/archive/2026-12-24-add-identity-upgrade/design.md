# Design

## Context

Tried with Keycloak 26.8.4 and keycloak-config-cli 6.6.0, on a realm of 0.2.0 where an
administrator had added a client, a role, an identity provider and a person, and had changed
the name of the realm. The client of `nano` was added, and all that was kept.

## Decisions

- **keycloak-config-cli, and not our own code.** It has the Apache 2.0 licence, it is
  maintained, and it creates or changes what a file says. With `kcadm`, which comes with
  Keycloak, we would have to write the comparison.
- **Only our client.** The sign-in flow, the external provider and the chat belong to the
  administrator after the first start. By default the tool deletes what is not in its file, so
  here it never deletes anything.
- **If it fails, `nano` does not start**, because the sign-in of its page would fail later with
  a message that is harder to understand.

## Risks / Trade-offs

- Changes of an administrator in the client `nano` last until a release changes that file.
- A future change in the rest of the realm needs its own decision.
- It is only for upgrades from 0.2.0, and 0.4.0 removes it (#79). Whoever has 0.2.0 must go
  through 0.3.0.
