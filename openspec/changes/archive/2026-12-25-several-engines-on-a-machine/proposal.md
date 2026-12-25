# Several engines on one machine

## Why

A GPU often has room for a big model and some small ones. A managed node has only one engine, so another
one needed another node, and the owner of the machine had to run another command.

## What Changes

- `node add chat-2 --on lab-1` adds a node on the machine of `lab-1`. Its owner does nothing.
- Each one has its engine, its model and its options, and is stopped, changed and removed alone.
- How they share the memory of the GPU is decided with the options of each engine.

Issue: #114.

## Capabilities

### Modified Capabilities

- `nodes`: managed nodes.

## Impact

A new column in the table of nodes.
