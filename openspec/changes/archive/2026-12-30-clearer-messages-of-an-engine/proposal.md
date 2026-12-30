# Clearer messages when an engine changes

## Why

On a real GPU, a download that failed was explained in seven lines, some of them empty. Ctrl+C ended after 12 silent seconds with a long trace, as if something had broken. And `node recipes` counted what it leaves out for all the GPUs, and not for the one of the machine.

## What Changes

- The reason of a failed download is one line.
- After Ctrl+C, the command says at once that it cancels, and ends without a trace, with the code 130.
- `node recipes` only counts the recipes for the GPU of the machine.
- The guide says that closing the terminal does not cancel the change.
