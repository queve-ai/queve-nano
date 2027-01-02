# The editions

queve-nano has **three editions, and each one has everything that the previous one has**. You install the one that you need, and
nothing of the larger ones runs: neither their services, nor their databases, nor their passwords. Everything that your
edition has is on from the beginning. Each edition needs the one below:

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 700, "rankSpacing": 30, "padding": 10}}}%%
flowchart TB
    services["<b>AI services</b>: the web chat"] --> web["<b>Web admin</b>: sign-in, and the page of the projects"]
    web --> models["<b>Models API</b>: the API with budgets, batches, nodes and monitoring"]
```

## Which one do I need?

| You want | Edition | In `.env` |
|---|---|---|
| That some programs or a few users use models with a budget, and administrators give them the keys | **Models API** | `EDITION=models-api` |
| That everybody enters with the account of the organization, creates their own keys and manages their projects | **Web admin** | `EDITION=web-admin` |
| That users who do not program use it too | **AI services** | `EDITION=ai-services` |

If you doubt, start with a smaller one: [changing it later](configuration.md#change-the-edition) is one line.

## What each one adds

| | Models API | Web admin | AI services |
|---|---|---|---|
| **What users have** | The API, also for [batches](batches.md) | The API and a page, `/portal` | The API, the page and the [chat](../users/chat.md) |
| **How users enter** | With a key | With the account of the organization, or one that an administrator creates | The same |
| **Who creates the projects** | Administrators, as teams of [LiteLLM](https://www.litellm.ai) | Administrators, with a command | The same |
| **Who creates the keys** | Administrators | Each user, in the page | The same. The chat does not need any |
| **Who adds people to a project and limits what they spend** | Administrators | The owners of each project | The same |
| **Personal budget** | No | Each user has one | The chat spends from it |
| **When a user leaves the organization** | Administrators delete their keys | Their keys are blocked by themselves | The same |
| **How users know what is left** | In [the start page](../users/start.md), or [with the API](../developers/api.md#budget) | Also in the page of the projects | The same |
| **What the address of the platform opens** | [The start page](configuration.md#who-helps-the-users) | The page of the projects | The chat |
| **Who sees the [dashboards](dashboards.md)** | Administrators, with a password | The users with a role, with their account | The same |
| **Where the platform is administered** | LiteLLM | LiteLLM and [Keycloak](https://www.keycloak.org) | The same |
| **Services that run** | 15 | 17 | 20 |
| **Memory, without models** | 1.5 GB | 2.3 GB | 3.0 GB |

All of them also have the [nodes](nodes.md), to use the GPUs of other machines, and the monitoring: dashboards, [alerts](alerts.md) and
search in the [logs](logs.md). [The services](services.md) says what each service is for.

In the AI services edition you can also install [experts, notebooks, a chat for each project and others](ai-services.md). They are optional,
and are not in the numbers of the table.

## Choose it

The script asks when installing, and `--edition` also chooses it: see [Install](install.md). To change it later, or to
turn off something that you do not use, see [Configuration](configuration.md).

## Take only a part of the code

Each edition is a directory of [`editions`](https://github.com/queve-ai/queve-nano/tree/main/editions), with its Compose
files, its routes, its options, its code and its tests, and none mentions the larger ones. In a fork you can delete the
directories that you do not need. The
[design](https://github.com/queve-ai/queve-nano/blob/main/openspec/changes/archive/2026-12-28-three-layers/design.md) says why it is so.
