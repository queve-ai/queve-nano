# Use the models that a machine already has

## Why

A managed node downloads its models again although the machine has them. They are tens of gigabytes, and on some
machines they do not fit twice.

## What Changes

- The owner of a machine can lend its directory of models, only for reading, as a volume with the label that the
  filter asks for.
- `node engine --weights <volume>` uses it, and then the engine asks nobody on the Internet.

The rules of the filter do not change: the owner decides it on the machine, and does not join again.

Issue: #128, second part.

## Capabilities

### Modified Capabilities

- `nodes`: the models of the machine.

## Impact

Without the option, nothing changes.
