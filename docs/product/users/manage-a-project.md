# Manage a project

**The Web admin edition and the AI services edition have this**, in the [page of the projects](projects.md). With the Models API edition, the administrator does it.

If you are an owner of a project, you decide who is in it. An administrator creates it, and says who its
owners are.

Open the project in `/portal`, and the tab *Members*:

![The members of a project, with what each one has spent and their limits](../images/members.png)

## Add members

Write their emails, one per line or separated by commas. Use the email of the account with which they
sign in.

- Whoever has signed in before joins at once.
- The rest stay invited for 30 days, and join the first time they sign in. Until then you can cancel
  the invitation.

The platform does not send emails: tell them the address, and that they can [create their
keys](projects.md#create-a-key) in the project.

## What each one spends, and its limit

You see what each member has spent this week, but not what they ask or generate. It can take a minute
to appear.

Anybody can spend all that is left of the project, and then the keys of all its members stop until
Monday. If you do not want that, press *Change* next to a user and write a weekly limit. Leave it
empty to remove it.

The spend is counted after each answer, so a few requests can pass the limit.

## Remove a member

Press *Change* next to the user, and remove them. Their keys of the project are deleted at once, and
it cannot be undone: if they come back, they need new ones. Their personal project and the others do
not change.

Whoever is disabled in the organization loses all their keys without anybody acting.

## Delete the project

At the end of *Members*, press *Delete it…* and write its name. The keys of all its members stop working at once, and also the applications and the batches that use it. **It cannot be undone.** What was spent stays in the platform, for the administrators.

## What you have to ask an administrator for

Another budget, other models or other owners.
