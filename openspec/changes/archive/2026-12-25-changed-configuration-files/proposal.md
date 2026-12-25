# Apply the configuration files that change

## Why

Docker Compose does not notice that the content of an embedded file has changed. After an upgrade, or after a change
of the price of the model, some services went on with the previous one.

## What Changes

- The services that use those files are created again when the files change, and only then.

## Capabilities

### Modified Capabilities

- `deployment`: changes of the configuration files.

## Impact

The first upgrade to this version creates those services again. The databases are not among them.
