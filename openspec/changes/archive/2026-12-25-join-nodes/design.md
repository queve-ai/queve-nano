# Design

```text
node:      engine <- tunnel client  ---- HTTPS 443 --->  Caddy /nodes -> tunnel server
platform:  LiteLLM -> tunnel server, a port for each node -> engine
```

- **Each node can only open its own port.** The server of the tunnel, Chisel, checks an anchored
  expression for each password. It cannot open tunnels to the internal services.
- **The node knows who it talks to.** The command has the fingerprint of the server, so that the
  tunnel is safe also with the internal certificate. The key of the server is calculated from
  `NANO_ENCRYPTION_KEY`, so it is the same after restoring a copy.
- **Nothing of ours runs on the machine**, only the image of Chisel, without privileges.
- **Approving is necessary**, because a node could announce the name of an existing model and
  receive its requests.
- **An approved model is a deployment of LiteLLM**, with its price, and there is no other list. The
  worker of `nano` asks each engine for its models every few seconds, and pauses or resumes its
  deployments with the pause that LiteLLM already has. It does not touch the others. Creating and
  deleting them each time was discarded, because it would lose what an administrator changes.
- **A node is away after 15 seconds without an answer**, not after one failure: a busy engine can
  be slow.
- **The port of a node is never used again**, because Chisel does not close the connection of a
  removed one, which could receive the requests of the next.
- **Pausing** first pauses the deployments and then waits until the metrics of the engine say twice
  that it has no requests. The engine is not stopped: that is of its owner.
- **The batches** already try again when an engine fails. When the gateway answers that the model is
  paused, the whole batch waits, so that its requests do not end as errors.

## Limits

- Removing a node does not close a tunnel that is already open, but nothing uses it.
- If the machine is turned off without pausing, its answers in progress are lost, and the client
  may receive them as if they were complete.
