# Design

What was gained and lost, and when to review it, is in `docs/development/own-code.md`, in
"The console of the projects".

## Decisions

- **The owners are in the metadata of the team.** Naming them administrators of the team needs
  a commercial licence of LiteLLM.
- **The role `view-users` of Keycloak is enough**, and it is a standard one. The fine-grained
  permissions are no longer needed.
- **The period of the members is an option of the team**, so whoever an administrator adds in
  LiteLLM also has it: their spend starts again from zero each week.
- **`nano` does not touch the users that are not people of Keycloak**, which an administrator
  can have created for a service.
