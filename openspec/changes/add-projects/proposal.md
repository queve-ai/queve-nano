# Projects, members and keys

## Why

The budget of the platform is shared out by projects, but today only an administrator can
create keys, one by one, and nobody else sees what is spent. That does not scale to a
community: whoever is responsible for a project should manage it.

## What Changes

- An administrator creates a project with its weekly budget, its models and its owners.
- The owners add and remove members, and see the spend of the project and of each member.
- Each person creates and revokes their own keys, on a web page with the single sign-on.
- The members share the budget of the project. An owner can set a limit for one of them.
- The page also shows the personal quota of the chat, and is in English and Spanish.
- Whoever leaves a project, or is disabled, loses their keys without anybody acting.

Requirements: PRJ-01 to PRJ-10, PRJ-12 to PRJ-15, IDN-04, IDN-05, GW-11.
Issue: #51.

**It changes PRJ-03:** owners manage the members on the page of the platform, and not in
the administration console of Keycloak. The reasons are in the design.

Configuration was not enough: without a commercial licence, the single sign-on of LiteLLM
is limited to 5 people, and nothing joins its teams with the groups of Keycloak.

Out of scope: the sensitivity of each project (M4), and spending from a project in the chat,
which always uses the personal budget.

## Capabilities

### New Capabilities

- `keys-page`: what each person and each owner can do on the web.

### Modified Capabilities

- `projects`: the owners set the limit of a member.

## Impact

- The first web pages of `nano`, with their stylesheet, and a client in Keycloak.
- The projects and their synchronization are in the change `add-project-sync`.
