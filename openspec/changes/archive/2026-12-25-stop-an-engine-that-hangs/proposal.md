## Why

An engine hung with a long text, on a real GPU, and its request never ended. To change the engine or to
stop it, the platform waits for its answers, and then gives up. The only way out was to remove the node.

## What Changes

- `node stop --now` stops the engine of a managed node without waiting for its answers.

## Impact

- Specs: `nodes`.
- Code: some 5 lines. `node remove` already had the option.
