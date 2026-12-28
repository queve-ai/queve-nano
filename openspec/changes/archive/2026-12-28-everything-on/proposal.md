# Everything that an edition has is on

## Why

In production, the nodes, the monitoring, the logs in one place and the managed nodes were off by default. Whoever installed it
had already chosen an edition to say how much they wanted, and then found that half of the pages of the documentation began with the
option that had to be turned on. Two ways of choosing the same thing were too many.

## What Changes

- Everything is on by default in every edition, in a trial and in production. A trial already had almost everything.
- Turning off a module turns off what it has inside. Before, `NODES=no` was an error with `MANAGED_NODES=yes`.
- The installation does not ask if the monitoring is wanted.
- A trial has a project with a key, `DEMO_KEY` in `.env`, and the installation ends with the command to use it. Before, a key had to be
  created in LiteLLM to try the API.
- A trial has an example administrator, who enters in the dashboards. Before, nobody could without giving a role in Keycloak first.
- The model of a trial is always `demo-model`, and not the name of the real one, which had to be looked for in `.env`.
- The documentation supposes that everything is on, and only the page *Configuration* says what can be turned off, and what is saved.

A deployment that is already installed does not change, because its `.env` has the options written.

Discarded: removing the options. A machine with little memory needs them, and they cost almost no code.

## Impact

More memory and more services by default: the figures are in the page *Editions*. In production, the platform accepts connections
of nodes from the beginning, only with a password that `node add` creates, and Komodo runs, whose administration only listens on
the machine itself.
