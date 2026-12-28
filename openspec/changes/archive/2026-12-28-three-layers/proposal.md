# Three layers

## Why

Everything is installed together, even if somebody only wants to serve models with budgets. They pay for it three times: in
memory, in services to operate, and in code to understand. And whoever makes a fork has to keep it all.

The project wants as little own code as possible (NFR-01). Here it means as little **for each administrator**: they install
only the layers that they need, and can take their code to a fork, to contribute or to maintain it on their own. The total
does not go down by itself.

What there was in 0.7.0:

| Part | Lines of own code | Memory, approximately |
|---|---|---|
| Models, the minimum: LiteLLM, PostgreSQL, Redis and the entry | 0 | 1 GB, in 4 containers |
| Flexible and batch prices | 155 | |
| Batches, also of images, audio and video | 1,030 | Not measured |
| Nodes and their metrics | 1,380 | Not measured |
| Web: single sign-on, pages, personal quota | 2,225, of which 910 are the design | 0.6 GB of Keycloak, and the pages |
| Chat | 60 | 0.5 GB |
| Installation, copies, database | 1,040 | |

The largest pieces, batches and nodes, do not need single sign-on. They depended on it only because they shared a file and a
process.

## What Changes

Three layers, one on top of the other:

1. **Models**: the gateway, with projects and keys that one or several administrators manage in LiteLLM. Without single
   sign-on, pages or chat. Batches, nodes and monitoring are optional modules, and monitoring is turned off by default.
2. **Web**: single sign-on, the page of projects and keys, and the personal quota.
3. **Services**: the chat, and others later, such as a page to make images.

Also:

- Whoever has a key sees what is left of its budget, through the API.
- A trial still has everything, and the layer can be chosen.
- **BREAKING**: there is no migration from 0.7. The platform is installed again, and the keys and the projects, created.
  `upgrade` says so before changing anything.

Out of scope: new services, and layers with their own versions.

[design.md](design.md) has how it is done, and what was discarded.

## Impact

The structure of the repository, the Compose files, the script, the own code and the guides. It is done in several pull
requests, each one with its own change. This one stays open until the last.
