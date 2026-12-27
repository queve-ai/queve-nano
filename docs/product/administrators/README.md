# For administrators

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

You install the platform and look after it. Almost everything is done with the script `./queve-nano`, in the
directory of the installation, and the rest in the administration of LiteLLM and Keycloak.

## By task

| To | Do | More |
|---|---|---|
| Try it on your computer | `./queve-nano install --deployment trial` | [First steps](first-steps.md) |
| Install it for your organization | `./queve-nano install` | [Install](install.md) |
| Add or remove a part, such as the chat | `CHAT`, `WEB`, `BATCHES`, `NODES` or `MONITORING`, in `.env` | [The layers](install.md#choose-the-layers) |
| Let a person in | Nothing, with the provider of your organization. If not, create them in Keycloak | [People](projects.md#people) |
| Give a person more budget | Change their team in LiteLLM | [The personal budget](projects.md#the-personal-budget) |
| Block a person | Disable them in Keycloak, and `./queve-nano people check` | [People](projects.md#people) |
| Create a project | `./queve-nano project create` | [Projects](projects.md#create-a-project) |
| Change a project | Its team, in LiteLLM | [Change or delete a project](projects.md#change-or-delete-a-project) |
| See what is spent | *Usage*, in LiteLLM | [See the spend](projects.md#see-the-spend) |
| Publish a model | *Models*, in LiteLLM | [Models](models.md#add-a-model) |
| Replace a model without anybody noticing | Its alias, in LiteLLM | [Replace a model](models.md#replace-and-retire-a-model) |
| Start an engine | `ENGINE` in `.env`, or its recipe on another machine | [Engines](engines.md) |
| Choose a model for a GPU | Its options, from the ones that work | [Tested models](tested-models.md) |
| Add the machine of somebody | `./queve-nano node add` | [Nodes](nodes.md) |
| Turn a machine off without cutting anybody | `./queve-nano node pause` | [Turn off a machine](nodes.md#turn-off-a-machine-or-use-it-for-something-else) |
| Give way to the chat, or let batches go faster | `BATCH_PARALLEL`, in `.env` | [Batches](batches.md) |
| Search in the logs | `LOGS=yes`, in `.env` | [Logs](logs.md) |
| Receive an alert if something fails | `ALERTS_TO`, in `.env` | [Alerts](alerts.md) |
| See how loaded it is | `/grafana`, with the role `admin` or `viewer` | [Dashboards](dashboards.md) |
| Copy the data | `./queve-nano backup` | [Operate](operate.md) |
| Upgrade | `./queve-nano upgrade` | [Upgrade](operate.md#upgrade) |
| Find out what fails | `docker compose ps --all` | [Troubleshooting](troubleshooting.md) |
| Know what each container does | `./queve-nano status` | [The services](services.md) |

## What to look at from time to time

- **The disk.** The models, the copies and the batches take the most, and nothing deletes the old
  copies.
- **The copies.** They stay on the same machine: take them to another one, protected, because they have
  the secrets.
- **The nodes**, with `./queve-nano node list`: if one is away, tell its owner.
- **The new versions**, in the [releases](https://github.com/queve-ai/queve-nano/releases).

## What to send to the others

- To the people: the address of the platform, and the [guide for users](../users/README.md).
- To the owners of a project: [Manage a project](../users/manage-a-project.md).
- To the owner of a machine, with the command of `node add`: the [guide for owners of a
  node](../node-owners/README.md).
