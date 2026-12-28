# Design of the three layers

## Context

The maintainer decided the layers, that each one needs the one below, and that there is no migration, on 2026-12-27.

## Structure

```text
layers/
  models/          LiteLLM, PostgreSQL, Redis, Caddy, credit of a key, prices
    batches/       optional: batches, also of images, audio and video
    nodes/         optional: GPUs of other machines
    monitoring/    optional: Prometheus, Grafana, alerts, logs
    engines/       recipes of the engines
  web/             Keycloak, page of projects and keys, personal quota
  services/chat/   LibreChat and its databases
install/           script and options, for all of them
```

The layers are together, so that it is seen at once what is a layer and what is of the whole project, as the installer, the
tests or the documentation. Each one has its Compose file, its routes in the entry, options, secrets, databases to copy, tests and guide.

## Decisions

### One repository, with a directory for each layer

| Alternative | Why not |
|---|---|
| Only more options, such as `CHAT=no` | What runs is less, but not the code: a fork keeps everything |
| Three products in one repository, each with its script and its version | Installation, copies and upgrades would be written three times, and somebody has to know which versions work together |
| Three repositories | The same, and one change is in several pull requests |

As the layers only talk through the API of LiteLLM, making them independent products is still possible later.

### A layer never mentions an upper one

A test looks for it in the code, the Compose files and the configuration. If something of a lower layer needs to know that
an upper one is there, the upper one says it when it is added:

| In 0.7.0 | In the layers |
|---|---|
| The page creates the key of the chat | The chat declares that it needs a key for each person, and the web creates it without knowing for what |
| One file with all the routes of the entry | Each layer adds its own |
| Grafana needs Keycloak | A local password, and single sign-on if the web adds it |
| One process for batches, nodes and people | One for each module, only if it is chosen |

### Compose files that are merged, and not included

Each layer adds its file to the ones below, in `COMPOSE_FILE`, as the local engine already does. An upper file can add to a
service of a lower one. With [`include`](https://docs.docker.com/reference/compose-file/include/), Compose does not merge
two definitions of the same service.

If avoiding a repetition makes the code complicated, it is repeated, and a test compares both.

### The installer reads what each directory declares

So it does not know the layers, and removing an upper directory leaves something that installs. It is the piece with the
highest risk of growing: if it does, repeating something is better.

What a directory declares is in its `layer.json`: its option, the ones that it needs, its secrets, which databases are copied
and what an upgrade replaces. The checks of some options, such as the identity provider, stay in the installer.

### One process for each part, with its routes and its work

The base has one program that starts the part that it is asked for. Each package declares its routes, periodic work, tables and
commands in `part.py`. Before, one process received the batches and another one sent them, and shared a disk.

### One database for the own code

The batches, the nodes and the web share one, next to the ones of LiteLLM and Keycloak in the same server, and each part has its
own tables. It is declared once, in `layers/models/database`, that is there if one of them is.

- **One for each part** was tried and discarded: it hardly takes more memory, but there are more places where to look when
  something fails. The maintainer decided it on 2026-12-28.
- **The same declaration in the three layers** was discarded too: some versions of Docker Compose reject it (2.38 does, and
  neither 2.24 nor 5.8 do).

### The development environment is the same layers

It was a Compose file of 626 lines, next to another one of 860 for the release, and a test compared their images. Now it is the
files of the layers, and one with the differences.

### One image and one version

The image of the own code has a package for each layer. Several images would only save disk, and somebody would have to know
which ones work together.

### The credit of a key, as OpenRouter says it

`GET /api/v1/key` answers in the format of
[OpenRouter](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key), because OpenAI has nothing for a
key without administration rights. It takes the limit that is going to be exhausted first: of the key, of the member or of
the project.

LiteLLM already answers `/key/info`, but it does not say what is left in the project, and `/team/info` also shows the keys
and the spend of the other members, so the entry does not publish it. A prototype, that asks LiteLLM with the key of who
calls, needed 30 lines and no container.

### Projects of the first layer, only in LiteLLM

Its interface and its API are enough: several administrators can have their own password, and a member can neither change
their budget nor create keys. A command of the script would be more own code for the same.

### The chat needs the web

Without single sign-on there is no budget for each person, which is what the platform is for.

### Without migration

While the versions are 0.x, a migration costs more than it gives.

## Risks

- **More combinations to test.** Continuous integration installs four, at the same time: the minimum, with modules, with the
  web, and everything.
- **The own code can grow** with the declarations of each layer. Each step says how much there is before and after.

## How to know that it is right

- The minimum has 4 containers, takes about 1 GB, and runs less than 200 lines of own code.
- Without `layers/web/` and `layers/services/`, the project installs and passes its unit tests. The integration tests and the
  development environment start everything: a fork removes the lines of its layers from `compose.yaml`.
- The total of own code does not grow. **It has grown** from 5,900 to 6,050 lines: 40 of the credit, and the rest, what each part
  declares. There are some 350 lines less of Compose files, which are not counted there.
