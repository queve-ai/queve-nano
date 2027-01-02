# AI services

An **AI service** is an application for the users of a project: a chat, experts that answer from documents, a transcription.
It can have a page and an API. The models that it uses are paid by the project that the user chooses, and its data are deleted with
that project.

The code is in [`ai-services/`](https://github.com/queve-ai/queve-nano/tree/main/ai-services). In these pages, the paths without
another root are inside that directory, and the commands run from it.

| I want to | Page |
|---|---|
| Write my first service | [Tutorial](tutorial/README.md) |
| Start from the template, and run what I have written | [Your own service](tutorial/4-your-own-service.md) |
| Look up a field, a function or a fixture | [Reference of the SDK](reference.md) |

## The pieces

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 500, "rankSpacing": 40, "padding": 10}}}%%
flowchart LR
    who["A user in a browser<br>or a program"] --> box
    subgraph box["One container"]
        direction LR
        frame["<b>Frame</b><br>sign-in, projects<br>and pages"] --> service["<b>Services</b><br>with the SDK"]
        service --> adapter["<b>Adapter</b><br>who calls and<br>who pays"]
    end
    adapter -->|"ADAPTER_SOURCE=nano"| nano["<b>queve-nano</b><br>people, projects<br>and models"]
    adapter -->|"ADAPTER_SOURCE=fixed"| other["<b>Another API</b><br>compatible with<br>the one of OpenAI"]
    adapter --> executors["<b>Executors</b><br>steps that are<br>not of a model"]
```

| Piece | What it does | Where |
|---|---|---|
| **Service** | What the user wants: its routes, its page, its data and its jobs. It is a Django application with a manifest, `queve-service.toml` | `services/<name>/` |
| **SDK** | The only thing that a service knows of the platform. It says who calls, asks the models, orders jobs, and keeps files and sealed data. It also has the double of the platform for the tests | `packages/queve-service-sdk/`, the Python package `queve_service` |
| **Adapter** | Answers what the SDK asks. It finds out who calls, in which project, and with which key the models are paid | `platform-adapter/` |
| **Frame** | The pages around the services: the sign-in, the projects, the list of services and the jobs. It mounts the page of each service | `frontend/src/container/`, and its server in `platform-adapter/container/` |
| **Executors** | The steps of a job that are not a request to a model, such as cutting an audio. Each one is another container, and only some services need them | `worker/`, and `executor/` of each service |

The SDK, the services, the adapter and the frame run in the same process. The queue of the jobs is also there, in threads.

`queve` is the name of the contract between a service and its platform. You see it in the names of the packages, in the addresses
(`/api/queve/v1/`) and in the fixture of the tests. A comment of the code that says "queve" speaks of the platform that answers the
contract; here, it is the adapter.

## Where a service runs

The code of a service is the same in the three places. Only what answers the SDK changes.

| Where | Who answers the SDK | Models | Page | Jobs |
|---|---|---|---|---|
| **Alone**, and in its tests | The double of the SDK | Simulated | ✅ Without the frame | ❌ Only in its tests |
| **In the container, with `ADAPTER_SOURCE=fixed`** | The adapter | Any API compatible with the one of OpenAI | ✅ | ✅ |
| **In the container, with `ADAPTER_SOURCE=nano`** | The adapter | The ones of queve-nano | ✅ | ✅ |

### With queve-nano

The edition *AI services* adds the container with
[`editions/ai-services/services/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/ai-services/services/compose.yaml).
The options of the installer are in `module.json`, in the same directory.

- **Users** sign in with the Keycloak of the platform.
- **Projects** and the key of each one come from the API for applications of the platform. Nobody pastes a key.
- **Models** are asked to LiteLLM, with the key of that user in that project. The budget and the limits are the usual ones.
- **Data** are in the PostgreSQL of the platform, in a database of their own. The jobs, their files and the keys that seal the data are
  in a volume.
- **Programs** call the API of a service with the same key that they use for the models.

### Without queve-nano

With `ADAPTER_SOURCE=fixed` there are no accounts and no projects to choose: one user, in one project, over any API compatible with the
one of OpenAI. The password of the pages and the key of the programs is `ADAPTER_PERSON_KEY`, and the models are asked with
`ADAPTER_OPENAI_KEY`.

There is no installer for this yet: it is for development. [Your own service](tutorial/4-your-own-service.md#see-it-whole) has the
commands.

### Copies, without queve-nano

With queve-nano, `./queve-nano backup` copies them. Alone, copy three things: the volume `data`, the database if there is one, and, apart from them, the file with `ADAPTER_SECRET`, without which the copy cannot be read. Stop the services meanwhile, so that everything is of the same moment:

```bash
C="docker compose --env-file $HOME/.config/queve-services.env -f platform-adapter/container/compose.yaml"
K="$C -f platform-adapter/container/copy.yaml"
$C stop proxy librechat mongodb services
$C exec -T database pg_dump -U postgres -Fc services > services.dump
$K run --rm --no-deps -T services tar -C /data -cf - . > data.tar
$K run --rm --no-deps -T --entrypoint tar mongodb -C /data/db -cf - . > chat-database.tar
$K run --rm --no-deps -T --entrypoint tar librechat -C /app -cf - uploads client/public/images > chat-files.tar
$C up -d --wait
```

Docker keeps in its log what a container started with `run` writes, which here is the copy: `copy.yaml` avoids it. To recover it, with empty volumes and the same secret, use the same commands with `-xf -` and the file in the input, and `pg_restore --clean --if-exists -d services` for the database.

## What this platform has

The SDK can do more than what this platform answers. Each optional part has a name, and a service can ask for it with
`service.platform.has("jobs@1")`.

| Capability | Here | What it is |
|---|---|---|
| `jobs@1` | ✅ | Jobs in the background |
| `files@1` | ✅ | The files of a user, given by reference |
| `events@1` | ✅ | Events of the platform and between services, and the deletion of a project |
| `pages@1`, `own-pages@1` | ✅ | Pages inside the frame, and whole pages of a service |
| `peers@1` | ✅ | The API of a service for the other ones |
| `federated-identity@1` | ✅ | The sign-in of an application that a service integrates |
| `marking@1` | ❓ | Invisible marks in what is generated. Only if the executors are configured to put them |
| `prices@1` | ❌ | Prices, budget and spend. The platform still applies the limits of the key |
| `notices@1` | ❌ | A message to the user when a job ends |
| `served-models@1` | ❌ | Models that a service offers in the API of the models |
| `anonymous-access@1` | ❌ | Use without an account |

What is not here answers `501 capability_absent`, with the name of the capability.

## Check what you change

| What | Command |
|---|---|
| The tests of one service | `scripts/test.sh hello` |
| The pages of all the services, and the frame | `scripts/test.sh web` |
| The SDK, the common package and the adapter. The adapter needs Docker, for its database | `scripts/test.sh sdk common adapter` |
| The executors of the jobs | `scripts/test.sh worker gpu` |
| Everything | `scripts/test.sh` |
| That each text has its translation | `python3 scripts/check_texts.py` |

They need [uv](https://docs.astral.sh/uv/) and `rsync`, and the pages also need Node.js with `npm`. They need neither a GPU nor
the platform. The output of each group is in `~/.cache/queve/services-tests/logs/`.

> [!NOTE]
> Many comments in the code cite `docs/design/…`, `docs/backlog/…` or `docs/service-development-guide.md`. They are the design documents of the
> platform where these services were written, in Spanish, and they are not in this repository. What a service needs to know is in these pages.
