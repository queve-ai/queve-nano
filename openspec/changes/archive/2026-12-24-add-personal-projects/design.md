# Design

## Context

Tried with LiteLLM 1.115.0, LibreChat 0.8.9 and Keycloak 26.8.4.

## Decisions

- **A personal project is a team of LiteLLM with one member**, `personal-<person>`. Budgets,
  keys and spend work as in any other project.
- **The key of the chat is made of a secret and the identifier of the person.** LibreChat can
  put that identifier in a header, but it cannot keep a key for each person without asking
  them for it. Only `nano` and LibreChat have the secret, and LiteLLM only stores a hash.
- **The shared key can only list the models.** If the key of a person fails, the chat gives an
  error instead of spending without a budget.
- **It is created before the first message.** When somebody signs in to the chat, the entry
  point asks `nano`, which looks in Keycloak for whoever arrived in the last 10 minutes. It
  does not need to know who is signing in. If that fails they enter anyway, and the worker
  creates it in its next check, which also covers those who were already there.
- **The default budget reaches those who still have the previous one**, and respects the ones
  that an administrator changed.
- **Without `CHAT_PERSON_SECRET` there is no chat**: the personal projects are created without
  its key, and the key is added if the chat arrives later.

- **The metrics no longer have people, keys or projects.** Each person now has a key and a
  project, so those labels would identify them, and with thousands of people there would be
  too many series. The spend of each one is in the database of LiteLLM.

## Risks / Trade-offs

- A program can exhaust the budget and leave its owner without the chat. The page shows it,
  and a key can have its own limit.
- With thousands of people, the first check after an upgrade takes minutes, because it creates
  their projects one by one. Meanwhile, whoever does not have one cannot use the chat.
