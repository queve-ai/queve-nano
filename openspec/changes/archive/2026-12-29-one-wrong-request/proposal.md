# A wrong request, and the certificate of an organization

## Why

Faults of 0.10.0, found when upgrading a platform with several nodes and when installing another one:

- **One wrong request leaves everybody without a model.** Who asks a model of transcription for a chat gets the 404 of its engine. LiteLLM takes a 404 as a fault of the machine and sets it apart: for some
  seconds, the right requests of the others get a 429. With one every few seconds, nobody can use that model.
- **With the certificate of the organization, an upgrade cuts everything.** The script stopped the entry at the beginning, so that it read the certificate again. Then it did not find the entry, took the platform
  as a new one, and started all the services at once instead of one after another. The entry was away for 34 seconds, and the answers in progress were cut. It happened in each `start` too.
- **The page of a project shows the old address of the API**, next to the key that somebody has just created. It answers 404.
- **A new version of the start page did not arrive by itself** to a platform that is upgraded: the installer looked for the name that it had before.
- **In a script that arrives by the standard input**, as in `ssh host bash -s`, `start` and `upgrade` read the rest of it.

## What Changes

- The gateway answers 400 to a request for a model of another type, and says the right address. The engine does not receive it. A model without a declared type is not checked.
- The entry is the last one to be replaced, also with the certificate of the organization. It is created again only if the certificate has changed, because it reads it when it starts.
- The page of a project has the address `/api/openai/v1`, and its test uses the one that the page shows.
- The entry is also replaced when the start page changes.
- `./queve-nano uninstall --help`, and the same for the commands without options of their own, shows the help instead of an error.
- `start`, `stop`, `status`, `backup` and `upgrade` do not read the standard input if it is not a terminal.

## Discarded

- **Not setting a machine apart after a 404**: a 404 of a request of the right type does say that the machine has a problem, such as that it no longer has the model.
- **Checking it in the entry**: Caddy does not know the types of the models.

## Impact

Who upgrades from 0.10.0 with their own certificate already uses the script of the new version, so that upgrade does not cut everything.
