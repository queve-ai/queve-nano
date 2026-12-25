# Hours of a node

## Why

A machine that other people use by day can only serve at night and at the weekend (NOD-05 and NOD-06).

## What Changes

- `node hours` chooses when a node can be used, with the same format as the hours of the batches.
- Ten minutes before the end the node receives nothing new. At the end its engine stops, and it starts again when its hours come.
- With hours, Docker does not restart the engine, so that it does not come back when the machine is turned on at another time.
- `HOLIDAYS` has the days that count as a Sunday, for the nodes and for the batches.

## Alternatives

- **The procedures of Komodo**, that run at an hour. They would stop the engine, but do not know when to stop sending requests, need two of
  them for each period, and do not try again if the machine was off.
- **A calendar file (iCalendar).** One more file to mount, and a format to read, for some 15 days a year.
- **Waiting for the engine to be quiet before stopping it.** The ten minutes are already the limit, so it would only save some of them.

## Impact

- Specs: `nodes`.
- Code: some 85 lines.
