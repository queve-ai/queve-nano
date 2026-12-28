# Containers without unnecessary privileges

## Why

Ten services had the capabilities that Docker gives by default, and could obtain others: the entry, Keycloak, the databases, FerretDB, Redis and the two that prepare something at the start.
A failure in one of them would give more to whoever uses it. The others already ran without them.

Issue: #216.

## What Changes

- Every service has `cap_drop: [ALL]` and `no-new-privileges`, and a test rejects a new one without them.
- PostgreSQL, the databases of FerretDB and Redis start with their own user. Before, they started as root to change the owner of their files, and then left it. The files already have the
  right owner, because the images create the directories with it.
- `restore` writes the databases with that user too, and not as root.
- Two services keep something. Caddy, `NET_BIND_SERVICE`, for port 443, and `DAC_OVERRIDE`, because the private key of the certificate of an organization usually can only be read by its
  owner, who is another user. The one that creates the internal certificate, `CHOWN`, to give the key to Keycloak.

## Discarded

- **Running Caddy without root.** Its volume belongs to root in every installation that already exists, and the private key of the organization could not be read.
- **Asking the administrator to change the owner of the private key.** An upgrade would leave the platform without its entry until they did it.

## Impact

The upgrade creates these services again, so the databases and the entry stop for some seconds, as when their version changes.
