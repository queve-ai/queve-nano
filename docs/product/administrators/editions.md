# The editions

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

queve-nano has **three editions, and each one has everything that the previous one has**. You install the one that you need, and
nothing of the larger ones runs: neither their services, nor their databases, nor their passwords. Each edition also has
**optional modules**, that you turn on and off.

```mermaid
flowchart BT
    models["<b>Models API</b><br>The API, with budgets"] --> web["<b>Web admin</b><br>Sign-in, and page of projects"] --> services["<b>AI services</b><br>For people who do not program"]
    batches([Batches]) -.- models
    nodes([Nodes]) -.- models
    monitoring([Monitoring]) -.- models
    chat([Chat]) -.- services
```

## Which one do I need?

| You want | Edition | In `.env` |
|---|---|---|
| That some programs or a few people use models with a budget, and you give them the keys | **Models API** | `EDITION=models-api` |
| That everybody enters with the account of the organization, creates their own keys and manages their projects | **Web admin** | `EDITION=web-admin` |
| That people who do not program use it too | **AI services** | `EDITION=ai-services` |

If you doubt, start with a smaller one: [changing it later](#change-the-edition-or-the-modules) is one line.

## What each one adds

| | Models API | Web admin | AI services |
|---|---|---|---|
| **What people use** | The API | The API and a page, `/portal` | The API, the page and the chat |
| **How they enter** | With a key | With the account of the organization, or one that you create | The same |
| **Who creates the projects** | You, as teams of LiteLLM | You, with a command | The same |
| **Who creates the keys** | You | Each person, in the page | The same. The chat does not need any |
| **Who adds members and limits what they spend** | You | The owners of each project | The same |
| **Personal budget** | No | Each person has one | The chat spends from it |
| **When somebody leaves the organization** | You delete their keys | Their keys are blocked by themselves | The same |
| **How they know what is left** | [With the API](../users/api.md#what-is-left) | Also in the page | The same |
| **What the address of the platform opens** | Nothing: only the API answers | The page of the projects | The chat |
| **Where you administer it** | LiteLLM | LiteLLM and Keycloak | The same |
| **Services that run, without optional modules** | 4 | 6 | 9, with the chat |
| **Memory, about, without models** | 1 GB | 2 GB | 2.5 GB, with the chat |

[The services](services.md) says which ones they are.

## The optional modules

| Module | From the edition | What it adds | By default, in production |
|---|---|---|---|
| **Batches**, `BATCHES` | Models API | `/v1/files` and `/v1/batches`: many requests that can wait, for less. Also images, speech, music, transcription and video | Yes |
| **Nodes**, `NODES` | Models API | The engines of [other machines](nodes.md), that connect without opening any port. For a GPU in the machine of somebody else, or behind a firewall | No |
| **Monitoring**, `MONITORING` | Models API | Metrics, [dashboards](dashboards.md) and [alerts](alerts.md), and the [logs](logs.md) in one place if you want. With *Web admin*, people enter in the dashboards with their account; without it, only you | No |
| **Chat**, `CHAT` | AI services | A chat in the browser. For now it is the only service of this edition | Yes |

*Web admin* has no modules of its own yet. A module of a larger edition than yours does nothing, although it says `yes`.

## Choose when installing

The script asks. In production the default is *AI services*. With options:

```bash
./queve-nano install --deployment production --base-url https://ai.example.org --edition models-api
```

To this, add `--nodes yes`, `--monitoring yes` or `--batches no`. [Install](install.md) has the rest of the options, such as
the certificate and the accounts.

A **trial** is *AI services* with all the modules, unless you choose another thing.

## Change the edition or the modules

They are options of `.env`, in the directory of the installation:

```bash
EDITION=web-admin
BATCHES=yes
NODES=no
MONITORING=no
CHAT=yes
```

Change what you want and run `./queve-nano start`. The other services go on, except for some seconds without an answer,
because the entry changes.

- **Going to a smaller edition does not delete any data**, and neither does turning off a module. If you choose it again,
  everything comes back.
- **From *Models API* to *Web admin***, the teams and the keys that you had still work. The page only shows a project to the
  people who are members of it with their account.

## Take only a part of the code

Inside, each edition is a **layer** on top of the previous one: a directory of [`layers`](../../../layers), with its Compose
files, its routes, its options, its code and its tests, and none mentions the ones above. In a fork you can delete the
directories that you do not need. The
[design](../../../openspec/changes/archive/2026-12-28-three-layers/design.md) says why it is so.
