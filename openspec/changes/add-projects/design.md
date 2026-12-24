# Design

## Context

Tried with Keycloak 26.8.4 and LiteLLM 1.115.0:

- an owner can add and remove the members of their group, and nothing else: neither other
  groups, nor the list of owners, nor the data of the people;
- but only if they can also **see everybody**, with name and email. Without that
  permission, adding a member fails;
- and only people who already exist in Keycloak, that is, who have signed in once;
- a limit for each member of a team works, and removing a member deletes their keys;
- a key can have two budgets, one for 5 hours and another for 7 days;
- the interface of LiteLLM has what a person needs, but its single sign-on is limited to 5
  people without a commercial licence, which is negotiated for each installation;
- with a temporary key of a person, LiteLLM only lets them create keys in their own teams
  and in their own name, and does not let them delete the ones of others;
- but with it they can also create a key without a team, which has no budget;
- spend is recorded after each request, so a request can pass just after the limit.

## Decisions

### What is expensive to change later

- **Keycloak is the source of the projects and the members; LiteLLM, of the keys and the
  spend.** `nano` stores nothing of its own about them. A project is the group `/projects/<id>`, with the
  subgroup `owners`, and its budget, models and labels are attributes. In LiteLLM it is a
  team with the same identifier.
- **The identifier of a project never changes**; its name can.

### Our own page, as small as possible

The page exists only because of the limit of the single sign-on of LiteLLM, and it leaves
everything that it can to the other components:

- **LiteLLM filters the keys.** To create, list or revoke them, `nano` acts with a temporary
  key of the person, and not as an administrator. The temporary key lasts minutes, is not
  for using models, and never reaches the browser. An error in our page cannot give access
  to the keys of somebody else.
- `nano` always sends the team, so that nobody creates a key without a budget.
- **`nano` filters what LiteLLM cannot know**: who is an owner, and therefore who sees the
  spend of the others and changes the members. There is a test for each wrong access.
- **The spend is one figure**, with its budget, for the project and for each member. Charts,
  history and the spend of each model stay in LiteLLM, for the administrators.

It would be removed if LiteLLM offered single sign-on without that limit. The reason also
goes in `docs/development/own-code.md`.

### Members on the page of the platform (changes PRJ-03)

The owner writes the email of a person. If the person has signed in before, they join the
project; if not, they stay invited and join the first time they sign in.

- The answer is the same whether or not the email belongs to somebody, so that nobody can
  use the page to find out who has an account.
- Until the person signs in, the invitation can be cancelled, and it expires after 30 days.
- The owner does not see the directory of the organization, only their own members.
- People who have never signed in can be invited.
- The owner uses one page for everything, and not a console made for administrators.

In exchange there is more own code, and an account of `nano` can change the members of any
project. That account cannot edit people or roles, and every change is written to the log
with who made it, because Keycloak only sees the account of `nano`.

The alternative, the console of Keycloak, needs no code for the members, but every owner
would see the name and email of the whole organization.

### The rest

- **The `worker` synchronizes every 5 minutes**, configurable, and also right after a
  change on the page. It computes what should be and corrects the differences, so a failed
  run is repaired by the next one.
- **The budget of a project is shared, without a limit for each member.** It is easy to
  understand, and nothing changes when somebody joins or leaves. In exchange, one person can
  exhaust it: every member sees what is left, the owner sees who spends it, and can set a
  weekly limit for a member. That limit lives in LiteLLM, which applies it.
- **The personal quota is on every page**, with what is spent and when it is renewed. Before,
  nobody could see it. It only pays for the chat.
- **Languages with gettext**, the standard of Python, through Babel: the texts are in English
  in the code, and each language is one file `messages.po`. Adding a language is adding its
  file, and a test fails if a text has no translation. The page follows the browser, and a
  choice of the person is kept in a cookie. Numbers and dates also follow the language.
- **The logo, the typeface (Plus Jakarta Sans, OFL) and the icons are served by `nano`**:
  the browser asks nobody else for them.
- **Weekly budgets**, and a key can also have one for 5 hours.
- **Removing somebody deletes their keys of that project.** Disabling a person blocks all
  their keys, and enabling them again unblocks them.
- **A project is not deleted when its group disappears.** Its keys are blocked and an
  administrator decides, because a mistake would lose the spend.
- **Pages rendered on the server**, with forms and hardly any JavaScript. The session is a
  signed cookie, and every form is protected against requests from other sites.
- **Amounts in credits.**

## Risks / Trade-offs

- The limits are not exact: with several requests at the same time, a project can spend a
  little more than its budget.
- An invitation trusts the email that the identity provider sends. The guide says that it
  must be a provider that verifies it.
- With many projects, 5 minutes may not be enough for a synchronization. It is measured
  with 200 projects before the milestone is accepted.
- The chat always spends from the personal budget, also for whoever is in several projects.
  Nobody has to choose, and a project never pays for something by mistake.
