# The web chat

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

Open the address of the platform and sign in with the account of your organization.
Choose a model at the top and write. The [documentation of LibreChat][librechat]
explains the rest. Files, web search, agents and code execution are disabled.

Your conversations are stored in the platform until you delete them. Their content is
not in the usage records.

## Budget

Everyone has a personal project, with a budget that is renewed every week. The chat spends
from it, and so do the API keys that you create in it: a program that exhausts it also stops
your chat until it is renewed. Then the chat shows an error with *Budget*, and trying again
does not help. What is left is in `/portal`. The chat never spends from your other projects.

## For administrators

The personal project is created when a person signs in for the first time. In the
administration of LiteLLM it is a team with the email of the person.

`PERSONAL_BUDGET` (5 credits by default) and `PERSONAL_BUDGET_PERIOD` (`7d`) in `.env` set the
budget of everybody. To give one person another one, change it in their team: it is kept when
the default changes.

[librechat]: https://www.librechat.ai/docs
