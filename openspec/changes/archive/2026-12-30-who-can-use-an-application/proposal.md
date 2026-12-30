# Who can use an application

## Why

Some applications are only for some people, such as the teachers, or one department. Today everybody who can sign in to the platform can use every application. With [its own credits](../2026-12-30-applications-with-their-project/proposal.md),
that also means that everybody spends what the administrator gives to it.

## What Changes

```bash
./queve-nano application add tutor --url https://tutor.example.org --own-project --each-user 2 \
  --allow ana@example.org --allow @physics.example.org --allow group:teachers --allow department=physics
```

- One rule is enough: a person, a domain of the emails, a group, or something that the provider of the organization says about them. Without rules, everybody, as until now. It is for any application, not only for the ones with their own credits.
- The groups are the ones that the provider sends, and also the ones that an administrator creates in Keycloak.
- Who cannot use it signs in, but the application receives an error, `not_allowed`, to tell them. `POST /applications/people/check` also says it, in `allowed`.
- What is not said again stays as it was, and `--allow any` removes the rules.
- `IDP_SCOPES`, in `.env`, for the providers that only send the groups if they are asked for with another scope.

## Decisions

- **The platform checks it, and not Keycloak in the sign-in.** Keycloak would need its own flow for each application, and shows an error of its own. The application explains it better.
- **It is checked in each request of the application**, so a rule that changes is for everybody at once. The key that somebody already has lasts up to a day, unless the rules change: then all the keys of the application end.
- **Only what some rule needs is kept.** Registering the application tells Keycloak to keep that claim, and when no application needs it, it is deleted from everybody. By default Keycloak ignores it without saying so: it has to allow the attributes that are not in its profile, that people neither see nor change.
- **The application does not receive the groups nor the other data**, only if the person can use it.
- **Capitals do not matter, nor the `/` at the beginning** of a group: some providers send it as a path.

## Not tested with a real provider

It is tested with another realm of Keycloak that sends groups and a text. Each provider has its own names, and some send identifiers in place of names. The guide says it, until it is tested with one.

## Discarded

- **Ending everybody's session when a rule needs something new**, so that it arrives at once. It would cut the chat of everybody. It arrives the next time that each person signs in, and the command says it.
- **LDAP**: the provider of the organization, or Keycloak, already reads it.
