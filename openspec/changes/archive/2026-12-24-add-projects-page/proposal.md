# The page of the projects of each person

## Why

People cannot see their projects or what is left of them: the single sign-on of LiteLLM is
limited to 5 people.

## What Changes

- A page in `/portal` with the projects of each person and what is left of each one, after
  signing in with the account of the organization.
- In English and Spanish, with the style and the logo of the project.

Keys and members come next, in the change `add-projects`, which has the design.

Requirements: PRJ-08 (projects), PRJ-10, NFR-11, NFR-14. Issue: #73.

## Capabilities

### New Capabilities

- `keys-page`: what each person can do on the web.

## Impact

- The client `nano` of Keycloak can now sign people in. An installation that already exists
  needs that change (#65).
