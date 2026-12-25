# The owner of a machine goes first

## Why

Who lends a machine needs it sometimes. Today they ask an administrator to pause it, or stop its containers and cut the answers
(NOD-12).

## What Changes

- `node owner` shows a script for the owner: `./queve-nano-mine python train.py` waits for the answers in progress, stops the engine that
  the platform manages, runs their program, and gives the machine back when it ends.
- `node access --first` chooses the project whose requests go first on a node.

## Alternatives

- **An account of the owner in the platform, with a button.** It is one more page, and does not work around a program.
- **That the platform watches the GPU and leaves when another program uses it.** The program of the owner would already have failed,
  without memory, and it needs own code on their machine.
- **Sending the program of the owner to the platform.** Their files would leave their machine.

## Impact

- Specs: `nodes`.
- Code: some 150 lines. On the machine, only a script of 12 lines with `curl`.
