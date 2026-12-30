# Say what has happened

## Why

On a real deployment, four things were said wrong, or not at all:

- A model whose machine is off answers 403, *Model is blocked*, as if it were forbidden. The programs do not try again, and the users ask for a permission that they already have.
- A project with a budget of 0.05 credits shows *0.0 of 0.0 credits*.
- With the disk full, the service of the logs stopped. Docker does not start again a service that fails at the start, and nobody knew it.
- The personal project of a user told the applications that the user was not its owner.

## What Changes

- **A model whose machines are all away or paused answers 503**, with `Retry-After`. The text still has *Model is blocked*, for who was looking for it. The 403 stays for when the project cannot use the machines that have the model. The batches wait in both cases, as before.
- **The budgets smaller than 0.1 are shown with two figures**, and what is spent of them. What is spent of a normal budget still has one decimal: *0.00012 of 5.0* is not better.
- **The alert of the services that do not answer also watches the logs**, if they are on.
- **A user is the owner of their personal project**, for the applications and with its key.

## Discarded

- **Starting the logs again from the platform**: something would have to control Docker, for a case that somebody has to look at anyway.
- **More decimals in all the amounts**: they are read worse, and almost always they are zeros.
