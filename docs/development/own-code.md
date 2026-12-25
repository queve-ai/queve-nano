# Own code, and why

queve-nano configures existing components before writing code. This page answers, for each
piece of own code, **why an existing component is not used directly**. Every file of
`src/nano`, `config` and `scripts` with code has to be here: `scripts/check_own_code.py`
fails otherwise. Remove the piece when its reason disappears, for example with a new version
of the component.

## What each feature costs, and what you lose without it

The goal is as little own code as possible: everything else is configuration of the components. This
is an overview, in lines without comments, and not an exact account: some features use the code of
others. All of them need the first row.

| Feature | Lines | Without this code | Where |
|---|---|---|---|
| The base: database, options and start | 300 | You have the chat, the gateway and the sign-in, configured by hand, and nothing of what follows | `src/nano/__init__.py`, `src/nano/__main__.py`, `src/nano/crypto.py`, `src/nano/database.py`, `src/nano/settings.py`, `src/nano/web.py`, `config/postgres/create-databases.sh`, `config/nano/create-database.sh`, `config/tls/create-certificate.sh`, `config/llama-cpp/download-model.sh` |
| Installation, copies and upgrades | 600 | You write the options and some 25 secrets in `.env`, and copy and restore each database yourself | `queve-nano`, `src/nano/init.py` |
| The chat, joined to the gateway | 60 | The chat does not have its list of models ready, and stops recognising people if the address changes | `config/litellm/create-chat-key.py`, `config/librechat/update-address.js` |
| Personal quota, and blocking who leaves | 230 | You create the budget of each person by hand. Whoever is disabled in Keycloak goes on using their keys | `src/nano/people.py` |
| Flexible and batch prices | 50 | Who can wait pays the same, and does not leave its place to the others | `config/litellm/service_classes.py` |
| Batches | 720 | There is no `/v1/batches`. Each person writes a program that sends their requests, and that goes on after a failure | `src/nano/batches.py`, `src/nano/batch_file.py`, `src/nano/worker.py` |
| Page of projects and keys | 800 | An administrator creates and delivers each key. The interface of LiteLLM only lets in 5 people with single sign-on without a licence | `src/nano/pages.py`, `src/nano/session.py`, `src/nano/keys.py`, `src/nano/languages.py`, `src/nano/static/page.js`, `src/nano/templates/base.html`, `src/nano/templates/home.html`, `src/nano/templates/problem.html`, `src/nano/templates/project.html`, `src/nano/templates/project_base.html`, `src/nano/templates/revoke.html` |
| The design of that page | 910 | It works the same, without the look of queve | `src/nano/static/site.css` |
| Owners who manage their project | 270 | An administrator adds and removes every member, and changes their limits | `src/nano/members.py`, `src/nano/projects.py`, `src/nano/templates/member.html`, `src/nano/templates/members.html` |
| Nodes with the engine of their owner | 530 | You configure the tunnel of each machine, and add and withdraw its models, by hand. Nobody tells you when its last answer has ended | `src/nano/nodes.py` |
| Nodes managed from the platform | 270 | The owner of each machine starts and changes its engine | `src/nano/managed.py`, `config/sockguard/managed-node.yaml` |

`scripts/check_own_code.py` fails if a number is wrong by more than 20 %. The Compose files, the
configuration of the components, the tests and the scripts of the repository are not counted.

## In the platform

| Piece | What it does | Why not an existing component |
|---|---|---|
| `src/nano/batches.py`, `src/nano/batch_file.py`, `src/nano/worker.py` | The batch API: files, batches and the worker that sends the requests | **LiteLLM** has `/v1/batches`, but only forwards it to a provider that runs batches. To store and own the files it uses a module that is not open source. **vLLM** runs a file of requests, but as a program that takes the whole engine, without budgets or keys. **Celery** distributes tasks, but does not have the API, the files, the budgets or the state of a batch: they would still be own code, plus one more service |
| `src/nano/database.py`, `src/nano/settings.py`, `src/nano/crypto.py`, `src/nano/web.py` | What the batch API needs: schema, options, encryption of the keys and HTTP | They only join libraries (psycopg, cryptography, Starlette). A migration tool or an ORM would be more code to configure than the three tables that there are |
| `src/nano/projects.py` | `nano projects create`: a project with its owners, its weekly budget and what its members can do | The interface of **LiteLLM** creates teams, but it does not know who the owners are without a commercial licence. See [the console of the projects](#the-console-of-the-projects) |
| `src/nano/people.py` | The personal project of each person, and blocking the keys of whoever is disabled or deleted in Keycloak | **LiteLLM** can give a budget to each end user, but it only works for the chat, and not for their keys. Neither does it know who arrives or is disabled: its keys do not depend on the sign-in. **Keycloak** does not tell it to anybody |
| `src/nano/session.py`, `src/nano/pages.py`, `src/nano/languages.py`, `src/nano/keys.py` | The page where each person sees their projects, and creates and revokes their keys | The interface of **LiteLLM**, because of the limit of its single sign-on (see below). The sign-in is a redirection and one request to Keycloak: **Authlib** or a proxy such as **oauth2-proxy** would be one more component to update for that. The languages are of gettext, with **Babel** |
| `src/nano/members.py` | The page where the owners manage the members of their project, and the invitations | **LiteLLM** needs a commercial licence for administrators of a team, and it only invites people to itself. In **Keycloak**, an owner would have to see everybody, and could not add whoever has never signed in |
| `src/nano/nodes.py` | The nodes: their passwords, which of their models are approved, and pausing them | **Chisel** has the tunnel, but not a list of machines. **LiteLLM** shares the requests and can pause a model, but does not know if the machine is there, nor when its answers have ended. See [the study](nodes-study.md) |
| `src/nano/managed.py` | The managed nodes: it turns the recipe of an engine into what Komodo starts, with the tunnel | **Komodo** starts any container and has a page for it, but does not know about models, the gateway, or waiting for the answers in progress |
| `config/sockguard/managed-node.yaml` | What the platform can do with the Docker of a managed node | It is the preset of **Sockguard** for Komodo, stricter: without folders of the machine or ports, and only with containers without capabilities |
| `src/nano/init.py`, `src/nano/__main__.py`, `src/nano/__init__.py` | `nano init`: the options of `.env`, their checks, the secrets, and what is calculated from them | **Docker Compose** reads a `.env` file, but neither generates secrets, nor checks the values, nor asks the identity provider for its addresses |
| `config/litellm/service_classes.py` | The price and the priority of the flexible and batch classes | **LiteLLM** has a price for `flex`, but it has to be written in each model, and none for `batch`. It does not turn the class into a priority of the engine, and lets anybody send their own priority |
| `config/librechat/update-address.js` | Lets people enter in the chat after a change of the address of the platform | **LibreChat** rejects whoever was identified by another address, and has no option for it |
| `config/litellm/create-chat-key.py` | The key with which the chat lists the models, and the first alias | **LiteLLM** only creates keys through its API, and an alias in its configuration file cannot be changed later in its interface |

## The console of the projects

Members create their keys, and owners manage their members, on pages of `nano`. These are the
two decisions behind them, with what was gained and lost, so that they can be reviewed. The
facts were checked with LiteLLM 1.115.0 and Keycloak 26.8.4, in December 2026.

### Why our own console

| Option | For | Against |
|---|---|---|
| **Our own page** (chosen) | One place for keys, members, spend and the personal quota. Each person only sees what is theirs. Our design and languages | It is own code to maintain. `nano` has to check who is an owner |
| The interface of LiteLLM | No code. It already has keys, teams and spend | Its single sign-on is limited to 5 people without a commercial licence, which is paid, yearly and negotiated for each installation. So is naming the administrators of a team |
| The console of Keycloak, for the members | No code. An owner can be limited to their group | An owner sees the name and email of the whole organization. Only people who have already signed in can be added. It has neither keys nor spend, and it is made for administrators |

LiteLLM does everything that it can also with our own page: it filters the keys of each person,
applies the budgets and limits, and records the spend.

**Review it if** LiteLLM offers single sign-on and administrators of teams without those limits,
or if an installation has its licence.

### Why the projects are in LiteLLM, and Keycloak is only the sign-in

| | LiteLLM is the source (chosen) | Keycloak is the source |
|---|---|---|
| A change of members or budget | Immediate, there is only one copy | It has to be copied: up to 5 minutes if it is made in Keycloak |
| Own code | Less: only who the owners are, and who was disabled | A synchronization that creates, corrects and removes teams and members |
| Speed | Reading a project takes 0.03 s | Almost 6 s for some 20 projects without changes, asking Keycloak for the members of each one |
| Permissions of `nano` in Keycloak | Only to read people | To change the members of any project |
| Administrators | Projects, budgets and members in LiteLLM | Members in Keycloak, and spend in LiteLLM |
| Projects in other services | They have to ask LiteLLM | Any service with the sign-in receives the groups of a person |
| Projects from the groups of the organization | Own code | Keycloak can map the groups of the external provider |
| Who changed the members | The log of `nano` | Also the events of Keycloak, but with the account of `nano` for what is done on the page |
| Changing LiteLLM for another gateway | The projects have to be moved, and also the keys and the spend | Only the keys and the spend |

It was first made with Keycloak as the source (#66), because owners were going to manage their
members in its console. With our own page, that reason disappeared, and it was changed (#67)
before any release.

**Review it if** another service needs to know the projects of each person, if they have to
come from the groups of the organization, or if LiteLLM is replaced.

## Scripts at the start

| Piece | What it does | Why not an existing component |
|---|---|---|
| `config/postgres/create-databases.sh`, `config/nano/create-database.sh` | A user and a database for each component | The image of **PostgreSQL** creates only one, and only the first time |
| `config/tls/create-certificate.sh` | The internal certificate of Keycloak | **Caddy** has certificates for the entry point, but LibreChat calls Keycloak inside the network, and only accepts HTTPS |
| `config/llama-cpp/download-model.sh` | Downloads the model of the trial and checks its SHA-256 | **llama.cpp** downloads models, but does not check that they are the expected ones |

## In the repository

| Piece | What it does | Why not an existing component |
|---|---|---|
| `queve-nano` | The script that installs and operates the platform | **Docker Compose** does all the work. But the first configuration and an upgrade are one more command, with a long `docker run`, and leaving out the chat needs to stop its services |
| `scripts/embed_configs.py` | The Compose file that each person has, in one piece | **Docker Compose** can use a file from a registry, but nobody can read or adjust it, it needs a very recent version, and it ignores the local configurations without any error |
| `scripts/complete_release.sh` | The script and the links in each GitHub release | **release-please** only writes the changes |
| `scripts/check_content.py` | Looks for the terms of a private list | **gitleaks** can look for them, but shows what it finds, and its rules would be in the repository |
| `scripts/check_english.py`, `scripts/check_docs.py`, `scripts/check_own_code.py` | Rules of this project: language, documentation of the release and this page | There is no tool for rules that are only ours |
| `scripts/check_openspec_change.py`, `scripts/classify_changes.py`, `scripts/check_pr_title.py` | A change of code brings its specification, documentation skips the slow tests, and the title follows the convention | **OpenSpec** validates the files, but not that they are there. The GitHub Actions of other authors for the rest would need more permissions than a few lines of Python |
