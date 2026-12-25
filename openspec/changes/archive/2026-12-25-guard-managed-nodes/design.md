# Design

- **The rules are on the machine**, inside the command that its owner runs. Changing them needs access
  to the machine: Komodo cannot, because it does not see that container.
- **One command with a Compose file**, because there are two containers and a volume for the socket that
  joins them. The agent does not have the socket of Docker.
- **The rules are the ones of the preset of Sockguard for Komodo**, with less: no folders, no ports, and
  every container has to leave its capabilities, as our recipes do.
- **It only sees what it creates**, by a label that Sockguard puts on it.
- **The agent has no capabilities either**, except the one to open a socket of another user.
- **Sockguard has no network.**

## Limits

- It does not limit the images, the memory, the disk or the outgoing network. The administrator chooses
  the image of the engine, so a closed list would be another product.
- Models that need permission work, but private registries do not: `docker login` is rejected.
