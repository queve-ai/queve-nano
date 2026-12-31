# Roles in a project, and one limit for each person

## Why

A project has owners and members, and everybody in it is a member of its team in LiteLLM. That does not fit two uses:

- **A course, or a whole organization.** LiteLLM reads and writes the list of members as a whole. Measured with LiteLLM 1.115.1, one process and 32 requests at once:

  | Members of the team | Requests a second | `/team/info` | 20 people added at once |
  |---|---|---|---|
  | 100 | 26 | 0.3 s | 20 |
  | 10,000 | 16 | 5.4 s | 18 |
  | 50,000 | 7 | 28 s | 4 |

- **Services that spend for a person.** The limit of a member only counts what they spend with their keys. A service that uses the key of the project needs another limit, and the person could spend the sum of both.

## What Changes

A shared project has three roles, and several people can have each one:

| | Owner | Editor | Consumer |
|---|---|---|---|
| Add and remove people, and choose their role | ✅ | ❌ | ❌ |
| Set limits, and delete the project | ✅ | ❌ | ❌ |
| Create keys for the API | ✅ | ✅ | Only if an owner allows it in that project |

- **The people of the shared projects, with their role and their limit, are in the database of `nano`.** The team of LiteLLM keeps the budget, the models and the spend of the project.
- **One limit for each person in each project**, whatever they use. An owner writes one for all the consumers, and can change the one of anybody.
- A project always has an owner, or somebody invited as one.
- `./queve-nano project people` shows and changes them for the administrator, who no longer sees them in LiteLLM.
- When it is upgraded, the owners go on as owners, the other members are editors, and each one keeps their limit.
- The personal projects do not change, nor does the Models API edition.

## Decisions

- **Everybody goes to the database, and not only the consumers.** With the editors in LiteLLM there would be two limits again, and two places to look at to know who is in a project.
- **The limit is the budget of an *end user* of LiteLLM**, `project:person`. LiteLLM checks it, counts it and renews it, so there is no accounting of our own. With 50,000 of them the speed is the one of a project with 2 members, and their renewal took 25 seconds, without delaying any request.
- **The key says who pays, and never who calls.** `payer.py`, in the gateway, removes the headers with which a caller can say who the end user is, and writes its own from the key: LiteLLM reads that header before anything of the body. A key of a person is of that person. A key of a service of the platform has to say who asks, or it is rejected. Any other key only spends from its project.
- **It is not a hook of LiteLLM.** The budget is checked in the authentication, before the hooks of a request.
- **`nano` creates and deletes the keys as the administrator**, after checking the role, because LiteLLM only lets the members of a team create them.
- **A key also says the role of its person.** The gateway does not read the database of `nano`, so the role is written next to the limit, in the end user of LiteLLM.
- **The applications receive `role`, and also `owner` until 0.13**, so that the ones that were made before do not lose their owners without an error.

## Discarded

- **A key for each consumer**, also for those who only use a service: 21 requests a second in place of 26, and 13 seconds to read the project.
- **`enforce_user_param`** of LiteLLM: it asks for the person in all the keys, and believes whoever calls.
