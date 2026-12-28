# For administrators

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

You install the platform and look after it. Almost everything is done with the script `./queve-nano`, in the
directory of the installation, and the rest in the administration of LiteLLM and, with the web, of Keycloak.

**You choose which services there are.** The platform has three [editions](editions.md): *Models API*, *Web admin*
and *AI services*, and each one has what the previous one has. They have optional modules. The last column says from which
edition a task is possible, or with which module. Without anything there, it always is.

## Start here

1. [The editions](editions.md): what there is, what each one adds, and which one you need.
2. [Install](install.md): a trial on your computer, or a deployment for real use.
3. [First steps](first-steps.md): what to do after it, with each edition.

## By task

| To | Do | More | It needs |
|---|---|---|---|
| Try it on your computer | `./queve-nano install --deployment trial` | [First steps](first-steps.md) | |
| Install it for your organization | `./queve-nano install` | [Install](install.md) | |
| Go to another edition | `EDITION`, in `.env` | [The editions](editions.md#change-the-edition-or-the-modules) | |
| Turn a module on or off, such as the chat | `BATCHES`, `NODES`, `MONITORING` or `CHAT`, in `.env` | [The modules](editions.md#the-optional-modules) | |
| Let a person in | Nothing, with the provider of your organization. If not, create them in Keycloak | [People](projects.md#people) | Web admin |
| Give a person more budget | Change their team in LiteLLM | [The personal budget](projects.md#the-personal-budget) | Web admin |
| Block a person | Disable them in Keycloak, and `./queve-nano people check` | [People](projects.md#people) | Web admin |
| Create a project | `./queve-nano project create` | [Projects](projects.md#create-a-project) | Web admin. If not, a [team](install.md#projects-and-keys) in LiteLLM |
| Change a project | Its team, in LiteLLM | [Change or delete a project](projects.md#change-or-delete-a-project) | |
| See what is spent | *Usage*, in LiteLLM | [See the spend](projects.md#see-the-spend) | |
| Publish a model | *Models*, in LiteLLM | [Models](models.md#add-a-model) | |
| Replace a model without anybody noticing | Its alias, in LiteLLM | [Replace a model](models.md#replace-and-retire-a-model) | |
| Start an engine | `ENGINE` in `.env`, or its recipe on another machine | [Engines](engines.md) | |
| Choose a model for a GPU | Its options, from the ones that work | [Tested models](tested-models.md) | |
| Add the machine of somebody | `./queve-nano node add` | [Nodes](nodes.md) | `NODES=yes` |
| Turn a machine off without cutting anybody | `./queve-nano node pause` | [Turn off a machine](nodes.md#turn-off-a-machine-or-use-it-for-something-else) | `NODES=yes` |
| Finish the batches sooner, if the GPU is almost idle | Raise `BATCH_PARALLEL`, in `.env`: how many requests of batches run at the same time | [Batches](batches.md) | `BATCHES=yes` |
| Keep the GPU for the interactive use at some hours | `BATCH_PAUSE_HOURS`, in `.env`: when the batches wait | [When they wait](batches.md#when-they-wait) | `BATCHES=yes` |
| Search in the logs | `LOGS=yes`, in `.env` | [Logs](logs.md) | `MONITORING=yes` |
| Receive an alert if something fails | `ALERTS_TO`, in `.env` | [Alerts](alerts.md) | `MONITORING=yes` |
| See how loaded it is | `/grafana`, with the role `admin` or `viewer` | [Dashboards](dashboards.md) | `MONITORING=yes` |
| Copy the data | `./queve-nano backup` | [Operate](operate.md) | |
| Upgrade | `./queve-nano upgrade` | [Upgrade](operate.md#upgrade) | |
| Find out what fails | `docker compose ps --all` | [Troubleshooting](troubleshooting.md) | |
| Know what each container does | `./queve-nano status` | [The services](services.md) | |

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
