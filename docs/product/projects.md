# Projects, for their owners

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

A project has a weekly budget, in credits, that its members share. An administrator creates it
and says who its owners are. The owners manage it in `/portal`, in the tab *Members*.

## Add members

Write their emails, one per line or separated by commas. Use the email of the account with
which they sign in.

- Whoever has signed in before joins at once.
- The rest stay invited for 30 days, and join the first time they sign in. Until then you can
  cancel the invitation.

The platform does not send emails: tell them the address, and that they can create their keys
in the project.

## What each one spends

You see what each member has spent this week, but not what they ask or generate. It can take a
minute to appear.

Anybody can spend all that is left of the project, and then the keys of all its members stop
until Monday. If you do not want that, set a weekly limit for a member with *Change*. Leave it
empty to remove it.

The spend is counted after each answer, so a few requests can pass the limit. After a failure of
Redis, that takes some seconds more.

## Remove a member

Their keys of the project are deleted at once, and it cannot be undone: if they come back, they
need new ones. Their personal project and the others do not change.

Whoever is disabled in the organization loses all their keys without anybody acting.

## What only an administrator can do

Change the budget, the models or the owners, or delete the project.
