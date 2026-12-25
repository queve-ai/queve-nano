# End a batch whose key was deleted

## Why

If all the requests in progress of a batch were rejected at the same moment, each one saw that there were others and none ended
the batch. It sent them again after 5 seconds, so it could happen again and again.

## What Changes

- Each request leaves the batch before it looks at whether there are others, so the last one always ends it.

## Impact

- Specs: `batch-api`.
- Code: two lines in the worker.
