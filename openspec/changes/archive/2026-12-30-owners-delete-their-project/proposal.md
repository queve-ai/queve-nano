# Owners delete their project

## Why

The owner of a project decides who is in it, but has to ask an administrator to delete it when it ends. So the old ones stay, with their members and their keys.

## What Changes

At the end of the tab of the members, an owner can delete the project. They have to write its name, because the keys of everybody stop at once and it cannot be undone.

## Decisions

- **Any owner can do it alone**, as with the members. The log says who.
- **What was spent stays in LiteLLM**, for the administrators.
- **The invitations are deleted too.** If not, who was invited would join another project with the same identifier.
- **The personal project cannot be deleted**: it has no owners, and it would be created again.
