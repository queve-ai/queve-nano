# Without what was only for 0.8

## Why

0.8 had its files in the directory `layers`, and the installer still deletes them. A release is only upgraded from the previous second number, so nobody arrives from 0.8 any more without going through another one, which already does it.

## What Changes

- The installer does not look for `layers`, and `restore` does not copy it.
- An upgrade from 0.8 goes through 0.9, 0.10 and 0.11, as the guide says.

## Decisions

- **The check of 0.7 stays**: it changes nothing and explains why. Without it, an upgrade would leave a platform that does not start.
