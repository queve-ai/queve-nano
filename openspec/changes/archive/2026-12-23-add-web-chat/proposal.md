# Web chat

## Why

People need to use the models without a program or a key: open a page, sign in with
the account of the organization and write.

## What Changes

- LibreChat is the page that people see when they open the platform.
- They enter with the single sign-on, which is the only way in.
- The chat calls the gateway with its own key and says who the person is, so the
  spend is recorded under their name.
- Everyone has a personal budget, 5 every 7 days by default, which can be changed
  for everybody or for one person.
- **BREAKING:** the development environment is opened at `https://127.0.0.1:8443`.
  Port 8080, without TLS, only has the API.

Requirements: GW-03 and IDN-01. Also NFR-02 and NFR-08.

Out of scope: files, web search, agents and code execution, which are disabled, and
the retention of conversations.

## Capabilities

### New Capabilities

- `web-chat`: the chat, its sign-in, and the spend and budget of each person.

### Modified Capabilities

- `development-environment`: HTTPS in the entry point.

## Impact

- Five services: `chat`, `chat-key`, `ferretdb`, `documentdb` and `certificate`.
- About 7 GB more of images.
- An existing environment has to be created again, because the realm of Keycloak is
  only imported on the first start.
