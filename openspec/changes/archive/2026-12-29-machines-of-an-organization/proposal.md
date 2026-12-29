# Machines without IPv6, and only for some networks

## Why

The first production deployment of 0.9.0 found two things that a machine of an organization usually has, and that nobody had tested:

- **IPv6 disabled in the kernel.** Komodo, which manages the nodes, listens on `[::]`. It ends with `Address family not supported by protocol`, starts again for ever, and the installation fails.
- **Only some networks can enter.** Docker publishes port 443 apart from the firewall. The guide said so, but not what to do.

## What Changes

- Komodo listens on `0.0.0.0`. Its port is only published on `127.0.0.1`, and the other services reach it by IPv4, so nothing is lost.
- The guide of the installation explains how to limit the networks with the chain `DOCKER-USER`, before Docker starts, and how to check it from outside.
- It also says that the realm *queve-nano* of Keycloak is called `nano` in its API.

The rules were tested on a machine with Docker 29, from another one: a network that is not in the list does not enter, one that is does, the containers still go out, and the rules are there after
Docker starts again, also if they had been deleted. For this last one the unit needs `PartOf=docker.service`.

## Discarded

- **That the installer writes the rules.** They are for everything that Docker publishes on the machine, and the firewall belongs to its administrator.
- **To run the script after Docker.** The containers would be open from the start of Docker until then.
- **Only `--bind-address`.** It chooses an address of the machine, and not who reaches it.

## Impact

Until this is released, a machine without IPv6 needs `KOMODO_BIND_IP: 0.0.0.0` in the service `komodo`, in `compose.override.yaml`.
