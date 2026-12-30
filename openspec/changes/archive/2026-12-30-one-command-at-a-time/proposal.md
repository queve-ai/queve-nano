# One command at a time, and no volumes without a name

## Why

- Two commands at once on the same node, or on the same platform, undo each other. The person who writes them reads the errors of Docker and Komodo, which do not say what to do.
- After changing the edition, `uninstall --delete-data` leaves an empty volume in Docker, without a name. The image of PostgreSQL asks for it also in the services that only create a database and end. FerretDB does the same.

## What Changes

- The commands that change the machine of a node (`engine`, `start`, `stop`, `hours`, `update`, `remove` and `recipes`, which looks at its GPU) are one at a time in each node. The second one ends at once, says it, and changes nothing. The others, such as `list`, `logs` or `pause`, work as always.
- What the platform does by itself, the hours and the new agents, waits for the command, and tries again later.
- `install`, `start`, `stop`, `backup`, `restore`, `upgrade` and `uninstall` are one at a time in each platform.
- If Komodo is still ending what a command left halfway, the message says it.
- No service leaves a volume without a name, and the script also deletes the one of a container that it replaces.

## Decisions

- **The second command ends, and does not wait.** A download can take an hour: who writes it decides.
- **Nothing is left locked.** The lock of a node is of the connection with PostgreSQL, and the one of the platform is of the process: both end with the command, also if it is killed.
- **One for each node, and not for each machine.** Two engines of the same machine can be changed at the same time, as until now.
- **Memory in place of a volume** in the services that keep nothing. Deleting the volumes without a name in `uninstall` would need to know whose they are, and Docker does not say it. An installation of before keeps the ones that it has until these containers are created again or removed.
