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

Everyone has a budget that is renewed every week. When it is exhausted, the chat shows
an error with *over budget*, and trying again does not help until it is renewed. The
keys of the API have their own budget.

## For administrators

The variables `PERSONAL_BUDGET` (5 by default) and `PERSONAL_BUDGET_PERIOD` (`7d`) set
the budget of each person on the first start. Later, change the budget `personal` in
the administration of LiteLLM.

To give one person their own budget, use the administration API. The person exists
after their first message, and is identified by their email:

```bash
. ./.env
curl http://127.0.0.1:4000/customer/update \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"user_id": "person@example.org", "max_budget": 20}'
```

[librechat]: https://www.librechat.ai/docs
