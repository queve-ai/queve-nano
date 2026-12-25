# Design

- **What runs on the node is the recipe** of `engines/`, the same file as for any other machine,
  with the tunnel next to it. Komodo receives both as one Compose file, so the owner only runs the
  agent.
- **The tunnel is still Chisel**, and the gateway does not know if a node is managed.
- **The agent only trusts this platform.** The command has the public key of Komodo, which is
  calculated from `KOMODO_PRIVATE_KEY`. Its invitation expires in a day, and is deleted when the
  first engine starts.
- **The keys of Komodo are in `.env`**, as the others, and not in a volume that the copies would
  forget.
- **Komodo has its own database**, apart from the one of the chat: entering in it would open the
  machines of the nodes.
- **`nano` uses the API of Komodo as its administrator**, and does not copy its data. It waits for
  each order to end, and shows what the machine said if it fails.

## Limits

- The agent can do anything on the machine. See the study for the alternatives.
- The agent does not update by itself: with a new version, its container has to be replaced.
