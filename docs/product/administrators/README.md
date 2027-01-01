# For administrators

This guide is for you if you install the platform for your organization, or look after it. The people who use its models have [their own guide](../users/README.md). Almost everything is done with the script `./queve-nano`, in the
directory of the installation, and the rest in the administration of [LiteLLM](https://www.litellm.ai) and, with the web, of [Keycloak](https://www.keycloak.org).

**An administrator chooses which services there are.** The platform has three [editions](editions.md): *Models API*, *Web admin*
and *AI services*, and each one has what the previous one has. The last column says from which
edition a task is possible. Without anything there, it always is.

## Start here

1. [The editions](editions.md): what each one adds, and which one you need.
2. [Install](install.md): a trial on your computer, or a deployment for real use.
3. [First steps](first-steps.md): what to do after it, with each edition.

## By task

| To | Do | More | It needs |
|---|---|---|---|
| Try it on your computer | One command | [First steps](first-steps.md) | |
| Install it for your organization | One command | [Install](install.md) | |
| Go to another edition | `EDITION`, in `.env` | [Change the edition](configuration.md#change-the-edition) | |
| Turn off what you do not use | Its option, in `.env` | [Configuration](configuration.md#turn-off-what-you-do-not-use) | |
| Let a user in | Nothing, with the provider of your organization. If not, create them in Keycloak | [Users](projects.md#users) | Web admin |
| Give a user more budget | Change their team in LiteLLM | [The personal budget](projects.md#the-personal-budget) | Web admin |
| Block a user | Disable them in Keycloak, and `./queve-nano people check` | [Users](projects.md#users) | Web admin |
| Create a project | `./queve-nano project create` | [Projects](projects.md#create-a-project) | Web admin. If not, [in LiteLLM](projects-in-litellm.md) |
| Change a project | Its team, in LiteLLM | [Change or delete a project](projects.md#change-or-delete-a-project) | |
| See what is spent | *Usage*, in LiteLLM | [See the spend](projects.md#see-the-spend) | |
| Publish a model that is not in a node | *Model Management*, in LiteLLM | [Add a model](models.md#add-a-model) | |
| Use the models of another queve-nano | `./queve-nano connect` | [Another platform](models.md#use-the-models-of-another-platform) | |
| Replace a model without anybody noticing | Its alias, in LiteLLM | [Replace a model](models.md#replace-and-retire-a-model) | |
| Let an application spend for its users | `./queve-nano application add` | [Applications](applications.md) | Web admin |
| Offer experts, notebooks, a chat for each project or transcription | `SERVICES_…`, in `.env` | [AI services](ai-services.md) | AI services |
| Start a model on a GPU | It depends on where the GPU is | [How it works](how-models-work.md) | |
| See which AI services work, and what they lack | `./queve-nano services` | [AI services](ai-services.md#when-a-model-is-missing-or-its-gpu-is-off) | AI services |
| Offer images, speech, music or video | `./queve-nano node engine`, with its price | [Images, audio and video](images-and-audio.md) | |
| Read scanned pages or take data out of documents | `./queve-nano node engine` | [Models for one task](one-task-models.md) | |
| Choose a language model for a GPU | `./queve-nano node recipes`, and `node engine --from` | [Language models](language-models.md) | |
| Add the machine of somebody | `./queve-nano node add` | [Nodes](nodes.md) | |
| Update the model of a machine | `./queve-nano node engine`, again | [Update a model](nodes.md#update-a-model) | |
| Turn a machine off without cutting anybody | `./queve-nano node pause` | [Turn off a machine](look-after-nodes.md#turn-off-a-machine-or-use-it-for-something-else) | |
| Keep the batches from slowing the chat | `--parallel`, in `node engine`: the most requests of a model | [How many at the same time](batches.md#how-many-requests-at-the-same-time) | |
| Keep the GPU for the interactive use at some hours | `BATCH_PAUSE_HOURS`, in `.env`: when the batches wait | [When they wait](batches.md#when-they-wait) | |
| Search in the logs | Open [VictoriaLogs](https://victoriametrics.com/products/victorialogs/), on the machine itself | [Logs](logs.md) | |
| Receive an alert if something fails | `ALERTS_TO`, in `.env` | [Alerts](alerts.md) | |
| See how loaded it is | `/grafana` | [Dashboards](dashboards.md) | |
| Copy the data | `./queve-nano backup` | [Operate](operate.md) | |
| Upgrade | `./queve-nano upgrade` | [Upgrade](operate.md#upgrade) | |
| Find out what fails | `docker compose ps --all` | [Troubleshooting](troubleshooting.md) | |
| Know what each container does | `./queve-nano status` | [The services](services.md) | |

## What to look at from time to time

- **The disk**, also the one of [the nodes](nodes.md#update-a-model). The models, the copies and the batches take the most, and nothing deletes the old
  copies.
- **The copies.** They stay on the same machine: take them to another one, protected, because they have
  the secrets.
- **The nodes**, with `./queve-nano node list`: if one is away, tell its owner.
- **The new versions**, in the [releases](https://github.com/queve-ai/queve-nano/releases).

## What to send to the others

- To the users: the address of the platform, and the [guide for users](../users/README.md).
- To the owners of a project: [Manage a project](../users/manage-a-project.md).
- To the owner of a machine, with the command of `node add`: [Lend your GPU](../users/lend-your-gpu.md).
