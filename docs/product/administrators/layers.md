# The layers

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

queve-nano is not one block. It has **three layers, one on top of the other**, and three optional modules. You install the
layers up to the one that you need, and nothing above it runs: neither its services, nor its databases, nor its passwords.

```mermaid
flowchart BT
    models["<b>Models</b><br>The API, with budgets"] --> web["<b>Web</b><br>Sign-in, and page of projects"] --> chat["<b>Chat</b><br>In the browser"]
    batches([Batches]) -.- models
    nodes([Nodes]) -.- models
    monitoring([Monitoring]) -.- models
```

## Which one do I need?

| You want | Install |
|---|---|
| That some programs or a few people use models with a budget, and you give them the keys | **Models** |
| That everybody enters with the account of the organization, creates their own keys and manages their projects | **Models and web** |
| That people who do not program use it too | **Everything** |

If you doubt, start with less: [adding a layer later](#add-or-remove-a-layer) is one option.

## What each one adds

| | Models | + Web | + Chat |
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
| **Services that run** | 4 | 6 | 9 |
| **Memory, about, without models** | 1 GB | 2 GB | 2.5 GB |

[The services](services.md) says which ones they are.

## The modules

They are added to the models, and do not need the web or the chat.

| Module | What it adds | When you need it | In production |
|---|---|---|---|
| **Batches**, `BATCHES` | `/v1/files` and `/v1/batches`: many requests that can wait, for less. Also images, speech, music, transcription and video | Almost always | Yes, by default |
| **Nodes**, `NODES` | The engines of [other machines](nodes.md), that connect without opening any port | If the GPU is in the machine of somebody else, or behind a firewall | No |
| **Monitoring**, `MONITORING` | Metrics, [dashboards](dashboards.md) and [alerts](alerts.md), and the [logs](logs.md) in one place if you want | If somebody depends on the platform | No |

With the web, people enter in the dashboards with their account. Without it, only you, with a password.

## Choose them when installing

The script asks. In production, by default there are the three layers and the batches. With options:

```bash
./queve-nano install --deployment production --base-url https://ai.example.org --web no    # models
./queve-nano install --deployment production --base-url https://ai.example.org --chat no   # and web
./queve-nano install --deployment production --base-url https://ai.example.org             # and chat
```

To these, add `--nodes yes`, `--monitoring yes` or `--batches no`. [Install](install.md) has the rest of the options, such as
the certificate and the accounts. A **trial** has everything, unless you say no to something.

## Add or remove a layer

They are options of `.env`, in the directory of the installation:

```bash
WEB=yes
CHAT=no
BATCHES=yes
NODES=no
MONITORING=no
```

Change what you want and run `./queve-nano start`. The other services go on, except for some seconds without an answer,
because the entry changes.

- **Removing a layer does not delete its data.** If you choose it again, everything comes back.
- **Adding the web to only the models**: the teams and the keys that you had still work. The page only shows the projects to
  the people who are members of them with their account.
- **The chat needs the web.** If you ask for it without the web, the script says so and changes nothing.

## Take only a part of the code

Each layer is a directory of [`layers`](../../../layers), with its Compose file, its routes, its options, its code and its
tests, and none mentions the ones above. In a fork you can delete the directories of the layers that you do not need. The
[design](../../../openspec/changes/archive/2026-12-28-three-layers/design.md) says why it is so.
