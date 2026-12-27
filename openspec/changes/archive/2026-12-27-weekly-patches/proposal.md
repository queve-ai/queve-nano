# Patches once a week

## Why

The new versions of the dependencies arrive by themselves, but nobody receives them until somebody publishes a release.
With more releases, going through each of them to upgrade would be too much work.

## What Changes

- A release that only has fixes is published once a week, if its CI is green. One with something new waits for the
  maintainer.
- An upgrade works from any version with the same second number, or the previous one.

Issue: #194.

## Alternatives

- A branch for the fixes of each release: they would not wait for what is new in `main`, but every fix would have to be
  made twice.

## Capabilities

### Modified Capabilities

- `deployment`: from which versions an upgrade works.

## Impact

The bot needs one more permission, to approve the checks of the pull request.
