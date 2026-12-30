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
- **Remove.** Disable or delete the user in Keycloak, in the realm `queve-nano`: all their keys are blocked,
  and enabling them unblocks them. It is checked every 5 minutes, and `./queve-nano people check` does it
  now. Disabling them only in the external provider stops them from signing in, and not their keys.
- **Limit who can use projects and keys**, with `ALLOWED_EMAIL_DOMAINS`.

To see the users, open [the console of Keycloak](operate.md#administration), choose the realm *queve-nano* in *Manage realms*, and go to *Users*. To disable one, open them
and turn off *Enabled*:

![A user in Keycloak, with the switch to disable them](../images/keycloak-user.png)

### The personal budget

`PERSONAL_BUDGET` (5 credits by default) and `PERSONAL_BUDGET_PERIOD` (`7d`) in `.env` set the budget of
everybody. To give one user another one, [change it in their team of LiteLLM](#change-or-delete-a-project), which has their email as its
name: it is kept when the default changes.

## Create a project

An administrator creates it with a command, in the directory of the platform:

```bash
./queve-nano project create physics-lab --name "Physics lab" \
  --budget 100 --model llm-chat \
  --owner alice@example.org --owner carol@example.org
```

```text
Project created: physics-lab
carol@example.org will be an owner when they sign in for the first time.
```

- `physics-lab` is its identifier, which never changes, and `--name`, the name that users see.
- `--budget` is in credits, and is renewed on Mondays.
- `--owner` is the email of who manages the project. Write the one of the account with which they sign in.
- `--model` is a model that it can use. Without it, it can use all of them.
- `--owner`, `--model` and `--label` can be repeated.
- With sensitive data, add `--trusted-nodes`: of the machines that their owners lend, it only uses
  [the ones of trust](look-after-nodes.md#which-projects-use-a-node).

The platform does not send emails: tell the owners the address, which ends in `/portal`. There they see their project, create their keys and [invite the
other members](../users/manage-a-project.md):

![The page of the projects of an owner, with the personal one and the new one](../images/project-owner.png)

## Change or delete a project

A project is a team of LiteLLM. Open its [administration](projects-in-litellm.md#enter) and go to *Teams*. The ones with an email as their name are the
personal projects:

![The teams of LiteLLM: the shared projects, and the personal one of each user](../images/litellm-teams-web.png)

Press the name of a project to open it:

![The settings of a project in LiteLLM, with its owners in the metadata](../images/litellm-team-settings.png)

- **To change its budget or its models**, open *Settings* and press *Edit Settings*.
- **To change its members**, use *Members*. Its owners can also do it, in the page.
- **To change its owners**, press *Edit Settings* and change `owners`, in the metadata. They are the identifiers of the users, which are in Keycloak.
- **To delete it**, use the bin of the list of teams. Its owners can also do it, in the page.

The changes are immediate.

Removing a member deletes their keys of that project.

To limit what one key can spend in some hours, besides the budget of its project, see [how to do it in
LiteLLM](projects-in-litellm.md#limit-what-a-key-spends-in-some-hours).

## See the spend

In the administration of LiteLLM, *Usage* shows it by day, by model, by project and by key. It has
neither the questions nor the answers:

![The spend of the teams, by day and by model](../images/litellm-usage.png)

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
