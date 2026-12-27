# The logs do not fill the disk

## Why

Docker keeps the logs of each container without a limit of size. With time, they fill the disk of the
platform, or the one of a node, and then the databases stop.

## What Changes

- Every service that stays running uses the driver `local` of Docker, which keeps the last 100 MB of each one.
- The same in the recipes of the engines, and in what the platform starts on a node.

Issue: #177. First part of OPS-02.

## Capabilities

### Modified Capabilities

- `deployment`: the size of the logs.

## Impact

An upgrade creates the containers again, as always, and their old logs are lost. A node keeps its containers
until its owner runs a new command, or the administrator starts its engine again.
