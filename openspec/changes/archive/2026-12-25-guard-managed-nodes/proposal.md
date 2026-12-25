# A filter between Komodo and the Docker of a node

## Why

Whoever controls Komodo is root on the managed nodes: its agent can start a container that reads the
whole disk. Komodo has no list of what is allowed.

## What Changes

- The command of a managed node also starts Sockguard on the machine. The agent only reaches Docker
  through it, and it rejects whatever our recipes do not need.
- The engine and the tunnel are in a network of their own, and the engine opens no port on the
  machine.
- `node remove` shows the command that removes the agent.

The alternatives are in [the study](../../../../docs/development/nodes-study.md). Issue: #98.

## Capabilities

### Modified Capabilities

- `nodes`: what the platform can do on a managed node.

## Impact

- One more container on each managed node, and Docker Compose 2.23.1 or later there.
- A platform on `127.0.0.1` cannot have managed nodes.
