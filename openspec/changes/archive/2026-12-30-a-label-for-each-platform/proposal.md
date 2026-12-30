# A label for each platform

## Why

The filter of a managed node only lets the platform touch what has its label. But the label was the same in all the platforms, `queve-nano`. If two of them use the same machine, for example the one of an organization and the one of a department, each one could stop the engines of the other, and mount its models.

## What Changes

- Each platform has its own label, that is made from the key with which its agents recognise it.
- The volume that an owner lends needs the label of the platform to which they lend it. The guide says how to read it.

## Decisions

- **The nodes that had already joined keep the previous label.** Their filter looks for it, and only the owner can change the filter. Each node remembers its own. If the owner runs the command of a new node, it has the new one.
- **From the key, and not from the address**: the address of a platform can change.

## Not included

- Two nodes with the same name, of two platforms, on the same machine: their containers have the same names, so the second one does not start. Use another name.
