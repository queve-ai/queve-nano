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

- **LiteLLM is the source of the projects, the members, the keys and the spend**, and Keycloak
  is only the sign-in. A project is a team, and its owners are in its metadata. The reasons,
  for and against, are in `docs/development/own-code.md`.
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

- An owner sees who joined and who is still invited, and so whether an email has signed in
  before. They need it to know whom to remind, and the log has every invitation.
- Until the person signs in, the invitation can be cancelled, and it expires after 30 days.
- The owner does not see the directory of the organization, only their own members.
- People who have never signed in can be invited.
- The owner uses one page for everything, and not a console made for administrators.

In exchange there is more own code. Every change is written to the log with who made it,
because LiteLLM only sees the administration key of `nano`.

### The rest

- **There is nothing to synchronize**: a change on the page is made directly in LiteLLM. The
  only periodic task blocks the keys of whoever is disabled in Keycloak.
- **`nano` keeps the metadata that it does not know** when it changes a team or a person,
  because LiteLLM writes its own there.
- **The budget of a project is shared, without a limit for each member.** It is easy to
  understand, and nothing changes when somebody joins or leaves. In exchange, one person can
  exhaust it: every member sees what is left, the owner sees who spends it, and can set a
  weekly limit for a member. That limit lives in LiteLLM, which applies it.
- **The personal project is one more project** on the page, without members, and what is left
  of it is on every page. The chat spends from it. If there is no chat, the page does not
  mention it.
- **Languages with gettext**, the standard of Python, through Babel: the texts are in English
  in the code, and each language is one file `messages.po`. Adding a language is adding its
  file, and a test fails if a text has no translation. The page follows the browser, and a
  choice of the person is kept in a cookie. Numbers and dates also follow the language.
- **The logo, the typeface (Plus Jakarta Sans, OFL) and the icons are served by `nano`**:
  the browser asks nobody else for them.
- **Weekly budgets**, and a key can also have one for 5 hours.
- **Removing somebody deletes their keys of that project.** Disabling a person blocks all
  their keys, and enabling them again unblocks them.
- **Pages rendered on the server**, with forms and hardly any JavaScript. The session is an
  encrypted cookie that lasts an hour: then Keycloak is asked again, without the password
  while its own session lasts, so that a disabled person is out. Every form is protected
  against requests from other sites.
- **Amounts in credits.**

## Measured

With 2,000 people and 200 projects, on a machine with 8 virtual CPUs and without a GPU:

- a page takes from 0.2 to 0.3 seconds. With `/user/info` of LiteLLM it took 0.6, because it
  is slow with many projects;
- the periodic check takes 12 seconds;
- the first check, which creates the personal projects, takes 8 minutes. Creating several at
  the same time only saves a third, because LiteLLM is the limit.

## Risks / Trade-offs

- The limits are not exact: with several requests at the same time, a project can spend a
  little more than its budget.
- An invitation trusts the email that the identity provider sends. The guide says that it
  must be a provider that verifies it.
- The chat always spends from the personal project, also for whoever is in several projects.
  Nobody has to choose, and a project never pays for something by mistake.
