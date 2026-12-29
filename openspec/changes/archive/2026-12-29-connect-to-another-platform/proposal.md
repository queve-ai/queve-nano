# Connect a platform to another one

## Why

To use the models of another queve-nano, an administrator writes each one by hand in the gateway: its address, its key, its type and its prices, that they have to look for. It is the most uncomfortable step for who develops an
application on their computer, and it also stops a department from using the large models of its organization.

## What Changes

`./queve-nano connect https://ai.example.org` asks for a key of the other platform without showing it, reads what the key can use in `GET /api/queve/v1/models`, and adds each model with its type, its description, what it can do, its
longest conversation and its prices.

- Repeating it updates them: it adds the new ones, changes the ones that have changed, and removes the ones that the key can no longer use.
- `connect status` says which platforms are connected, their models, and what is left to each key. `disconnect` removes the models.
- `--model` chooses some of them, and `--prefix` puts something before their names. A name that already exists here is not touched: it says so.
- **A project with `--trusted-nodes` cannot use them**, because its data would leave the platform.
- It says, before adding anything, that everything is paid by that key, and that the other platform receives what the users write.

## Decisions

- **It works in every edition and also in production.** So it cannot live in the module of the nodes, nor in the one of the web, that can be turned off. It runs inside the container of the gateway, as the example project of the installation already does: a service of its own would only be more to maintain.
- **The check of the projects goes in the gateway of the base**, because the one of today is in the module of the nodes.
- **The key is only kept by the gateway**, that encrypts it, in a *credential* of LiteLLM that the models refer to. It is not written in `.env`, nor shown. So repeating the command does not ask for it again, and changing it does not touch the models.
- **What needs that key is asked by the gateway itself**, in an address that is only for the administrator and that the entry does not publish: what is left, and the models.
- **A model that changes is added again before the previous one is removed**, so it is always there.
- **When the other platform rejects the key, or it has no credits left, the user receives a 503.** LiteLLM passes on the 401 and the 422 of the other one, measured, and then the user looks for a fault in their own key or budget, that are right.
- **A price that is negative is rejected**: the other platform writes it, and a request would give credits.
- **The other platform has to be 0.10 or newer**, that is when the addresses of its API changed. If not, it says so.

## Discarded

- **Reading the models all the time**: a model that disappears there would disappear here without anybody knowing why. The administrator repeats the command.
- **Taking the class of each request to the other platform**: `flex` and `batch` have their own prices there. For now, the batches and the flexible requests of here are normal requests there, and the guide says it.
- **Any provider that is compatible with OpenAI**: it does not say the type nor the price of each model. That is still done by hand.
