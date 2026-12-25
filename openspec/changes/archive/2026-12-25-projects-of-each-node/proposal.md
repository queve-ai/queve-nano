# Which projects can use each node

## Why

The owner of a machine can read the requests that arrive at it. A project with sensitive data needs to avoid the machines that are not
of trust, and an owner may want to lend theirs only to their project (NOD-09, NOD-10, MOD-11 and PRJ-11).

## What Changes

- `node access` chooses the projects of a node, and if it is of trust.
- `project create --trusted-nodes` creates a project that only uses the nodes of trust and the engines of the platform.
- A hook of the gateway removes, for each request, the machines that its project cannot use.

## Alternatives

- **Another name for the model on those nodes, with groups of access.** Without own code in the gateway, but each person has to know
  the two names, the model of a project cannot be shared between machines, and the chat shows both.
- **The routing by tags of LiteLLM.** It is configuration only, but the tags also come in the request, so that whoever asks could
  choose them, and it does not say "all of them except".

## Impact

- Specs: `nodes`.
- Code: some 70 lines, 45 of them in the gateway.
