# Time for a large engine in a node

## Why

The first start of an engine of 18 GB in a managed node ended in `upstream request timed out`, and the node stayed without an engine. With the image already there, the same command worked.

It was not the download, that has no limit. The filter of the node waits 30 seconds for the first answer of Docker, and creating the container of a large image with a busy disk takes longer. Reproduced with the filter
and a simulated Docker that takes 75 seconds: it cut the creation of the container after 30, and not the download.

## What Changes

- The filter waits 30 minutes for Docker.
- The guide says how the owner of a machine removes what is left when the platform no longer exists.

## Discarded

- **No limit**: a Docker that does not answer would leave the command waiting for ever.
- **Only for the creation of containers**: the filter does not have a limit for each request.

## Impact

The platform cannot change the filter of a machine, so the nodes that were already added keep the one that they have. If the message appears there, repeat the command.
