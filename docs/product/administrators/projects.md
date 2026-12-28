# Users, projects and spend

**This page is from the [edition](editions.md) *Web admin*.** With *Models API*, administrators create the
[projects and the keys in LiteLLM](projects-in-litellm.md).

Users sign in with [Keycloak](https://www.keycloak.org). Everything that they spend is in [LiteLLM](https://www.litellm.ai), in projects. There are two kinds:

| | Personal project | Shared project |
|---|---|---|
| Who creates it | The platform, the first time that the user signs in | An administrator, with a command |
| Who spends from it | That user: their chat and their keys | Its members, with their keys |
| Who changes the members | Nobody | Its owners, [in the page](../users/manage-a-project.md) |
| Budget | The same for everybody, unless an administrator changes one | The one that the administrator chooses |

## Users

- **Add.** With an external provider, whoever has an account there can enter. If the administrators create the
  accounts, they do it [in Keycloak](install.md#users).
- **Remove.** Disable or delete the user in Keycloak, in the realm `nano`: all their keys are blocked,
  and enabling them unblocks them. It is checked every 5 minutes, and `./queve-nano people check` does it
  now. Disabling them only in the external provider stops them from signing in, and not their keys.
- **Limit who can use projects and keys**, with `ALLOWED_EMAIL_DOMAINS`.

### The personal budget

`PERSONAL_BUDGET` (5 credits by default) and `PERSONAL_BUDGET_PERIOD` (`7d`) in `.env` set the budget of
everybody. To give one user another one, change it in their team of LiteLLM, which has their email as its
name: it is kept when the default changes.

## Create a project

Its owners must have signed in at least once:

```bash
./queve-nano project create physics-lab --name "Physics lab" \
  --budget 100 --model llm-chat --owner alice@example.org
```

`--owner`, `--model` and `--label` can be repeated. Without `--model`, the project can use all
the models. The budget is in credits, and is renewed on Mondays.

With sensitive data, add `--trusted-nodes`: of the machines that their owners lend, it only uses
[the ones of trust](look-after-nodes.md#which-projects-use-a-node).

## Change or delete a project

A project is a team of LiteLLM, in *Teams* of its [administration](operate.md#administration). There
an administrator changes its budget, its models or its members, and deletes it. The changes are immediate. The owners are
the identifiers in `owners`, in the metadata of the team.

Removing a member deletes their keys of that project.

## See the spend

In the administration of LiteLLM, *Usage* shows it by day, by model, by project and by key. It has
neither the questions nor the answers.

The credits are the unit in which administrators write the [prices of the models](models.md#add-a-model). LiteLLM shows
them as dollars. A model without a price does not spend any budget.

[Prometheus](https://prometheus.io) has the other view: how loaded the gateway and the engines are, without users or
projects.

## Options

They go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `PERSONAL_BUDGET` | 5 | Credits of each user |
| `PERSONAL_BUDGET_PERIOD` | `7d` | How often they are renewed |
| `ALLOWED_EMAIL_DOMAINS` | All of them | Email domains that can use projects and keys, separated by commas |
| `PEOPLE_CHECK_SECONDS` | 300 | Seconds between two checks of the users |
