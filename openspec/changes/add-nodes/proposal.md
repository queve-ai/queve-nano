# Nodes: other machines with GPUs

## Why

An organization has GPUs in several machines. Some are lent, some are behind a firewall, and some
are only free at certain hours. Today each engine is added by hand, its port has to be reachable,
and turning a machine off cuts the answers in progress.

## What Changes

- **Nodes**: an administrator adds a node with a command, and gets another one to run on the
  machine. The machine only opens a connection to the address of the platform.
- **Its models appear and disappear by themselves** in the gateway, with the same name on several
  nodes if they have the same model.
- **Withdrawal without cuts**: the node receives nothing new, ends its answers, and then stops.
- **Schedules**: hours of each node, and a calendar of days without service.
- **Trust**: the models of a less trusted node have another name, that only the projects that an
  administrator chooses can use.
- **Batches wait** at the hours that the administrator chooses, when an engine is busy, or when few
  nodes are left.

Requirements: NOD-02 to NOD-11, MOD-11, PRJ-11, DEF-06. NOD-02, NOD-04 and NOD-11 no longer name
GPUStack. Issue: #89.

## Capabilities

### New Capabilities

- `nodes`: joining, withdrawing, schedules and trust.

### Modified Capabilities

- `batch-api`: when batches wait.

## Impact

- A small service, the tunnel, which only runs if there are nodes.
- A new table in the database of `nano`.
- The engines added by hand in LiteLLM keep working.
