# Users, projects and spend

**This page is from the [edition](editions.md) *Web admin*.** With *Models API*, administrators create the
[projects and the keys in LiteLLM](projects-in-litellm.md).

Users sign in with [Keycloak](https://www.keycloak.org). Everything that they spend is in [LiteLLM](https://www.litellm.ai), in projects. There are two kinds:

| | Personal project | Shared project |
|---|---|---|
| Who creates it | The platform, the first time that the user signs in | An administrator, with a command |
| Who spends from it | That user: their chat and their keys | Its people, with their keys |
| Who chooses its people | Nobody | Its owners, [in the page](../users/manage-a-project.md), and the administrators, [with a command](#the-people-of-a-project) |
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

The platform does not send emails: tell the owners the address, which ends in `/portal`. There they see their project, create their keys and [add the
other people](../users/manage-a-project.md):

![The page of the projects of an owner, with the personal one and the new one](../images/project-owner.png)

## The people of a project

Each one has a role, that says what they can do there:

| | Owner | Editor | Consumer |
|---|---|---|---|
| Add and remove people, choose their roles and their limits | ✅ | ❌ | ❌ |
| Delete the project | ✅ | ❌ | ❌ |
| Create keys for the API | ✅ | ✅ | Only if an owner allows it, and only for the types of model that the owner chooses |

The owners do it in the page. You need this if the only owner has left, or to prepare a project for others:

```bash
./queve-nano project people physics-lab
./queve-nano project role physics-lab dan@example.org owner
./queve-nano project remove physics-lab carol@example.org
```

- `people` lists them, with their role, what they have spent this week and their limit. Who has never signed in is there as *invited*.
- `role` adds somebody, or changes the role of who is already there.
- `remove` takes them out, and deletes their keys of that project.
- **A project always has an owner**: the last one cannot be removed, nor have another role. Make somebody else an owner first.

LiteLLM does not know who is in a shared project: what you change in *Members*, there, does nothing.

A project can have tens of thousands of consumers, such as everybody in an organization.

## Let people join by themselves

A project can be open, so that its owners do not have to add thousands of people, for example for an expert about the rules of a university:

```bash
./queve-nano project open regulations --allow @example.org --each-user 1
```

- **Who fulfils a rule can use it as a consumer.** They find it in the [AI services](ai-services.md), or open a link to one of its experts. They join the first time that they use it, and until then its owners do not see them. The others do not see the project.
- `--allow` is `any`, for everybody who can sign in, or one of [the rules of the applications](applications.md#who-can-use-it): an email domain, a group, or what the provider of your organization sends. Repeat it for more: one is enough.
- `--each-user` is the credits that each consumer can spend each week. It is needed, unless the owners have already written a limit.
- **Only an administrator can open a project.** Its owners see it in *People*, with the rules and how many people have joined, but not who they are. They still choose [what the consumers can use](../users/manage-a-project.md#what-the-consumers-can-use), and can take somebody out by their email, who then does not come back. `./queve-nano project people` does show them to you.
- If somebody stops fulfilling the rules, they leave the project the next time that they use it.

To change the rules, run the command again with all of them. To close it:

```bash
./queve-nano project close regulations
```

Who joined by themselves leaves the project. Who was added by somebody stays. If you open it again, whoever an owner had removed does not come back.

## Change or delete a project

A project is a team of LiteLLM. Open its [administration](projects-in-litellm.md#enter) and go to *Teams*. The ones with an email as their name are the
personal projects:

![The teams of LiteLLM: the shared projects, and the personal one of each user](../images/litellm-teams-web.png)

Press the name of a project to open it:

![The settings of a project in LiteLLM](../images/litellm-team-settings.png)

- **To change its budget or its models**, open *Settings* and press *Edit Settings*.
- **To change its people**, do not use LiteLLM: see [the people of a project](#the-people-of-a-project).
- **To delete it**, use the bin of the list of teams. Its owners can also do it, in the page.

The changes are immediate.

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
