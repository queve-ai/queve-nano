# Design

The decisions about projects are in the change `add-projects`. These are the ones of the
synchronization, tried with Keycloak 26.8.4 and LiteLLM 1.115.0.

## Decisions

- **The account of `nano` has fine-grained permissions**: to view and manage the groups, and
  to view people and change their groups. With the role `manage-users`, which is simpler, it
  could also change passwords. Keycloak also stops it from adding somebody to a group with
  administration roles. It is declared in the file of the realm, without code.
- **Everything is read before changing anything**, so an error of Keycloak removes nobody.
- **A disabled person keeps their keys, blocked**, and so does whoever has an email domain
  that is no longer allowed. Deleting them would make a mistake in the options permanent.
  The keys that `nano` blocks are written in the metadata of the person in LiteLLM, so that
  enabling them does not unblock a key that an administrator had blocked.
- **`nano` only touches its teams and the people of Keycloak**, marked in their metadata.
  Everybody is compared, and not only the members: whoever is in no project, or was deleted
  from Keycloak, can still have a key.
- **Each member has a weekly period, even without a limit**: without it, LiteLLM never starts
  their spend again from zero, and it could not be shown for each week.
- **The identifier of the person is the one of Keycloak**, and not their email, which can
  change.
- **The synchronization runs in the worker of the batches**, and not in another service. A
  lock in PostgreSQL prevents two at the same time.

## Risks / Trade-offs

- `nano` now has the administration key of LiteLLM. Neither service is reachable from the
  outside with it, except through the pages, which check each permission.
- Keycloak only reads the file of the realm the first time. An installation that already
  exists needs the client and its permissions to be added: issue #65.
