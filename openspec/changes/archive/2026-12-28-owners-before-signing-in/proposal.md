# Owners who have not signed in yet

## Why

`project create` rejected an owner who had never signed in. With the provider of an organization, the platform does not know anybody until then, so an
administrator could not prepare the projects of a course or of a laboratory: first they had to ask each owner to sign in.

The members did not have this limit: an owner can invite an email, and that person joins when they sign in.

## What Changes

The invitations also have owners. If the email is not known, the project is created and the owner stays invited. The first time that they sign in, they
join and are added to its owners.

- The invitation of an owner does not end, because nobody else could repeat it, and another owner cannot cancel it.
- The email is checked as before, with its domain, and the command says who has not signed in yet.
- Creating a project deletes the invitations of an older one with the same identifier: if not, they would own the new one.

Discarded: creating the account in Keycloak beforehand. With an external provider, the first sign-in would find an account that is not linked to it.

**What it supposes**, as the invitations of members do: that the provider of the organization does not let anybody choose the email of another person.

## Impact

The edition *Web admin*: the command, and a column in the table of the invitations.
