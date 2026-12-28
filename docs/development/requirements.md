# queve-nano — Product requirements

*This document is the only source of the requirements. OpenSpec changes cite the IDs they cover, and a change of scope edits this document in the same pull request.*

## 1. Purpose

queve-nano is a **local AI platform, that shares the compute of different GPUs among many people** (for example, those of a university, a research centre or a company), each one with a budget. It is built from existing open-source components with **the minimum amount of own code**. It offers:

- a web chat and an OpenAI-compatible API, with single sign-on against the organization's identity provider;
- API keys per person and per project, with a weekly budget;
- models published under stable **aliases by use**, with a managed life cycle;
- GPU and CPU nodes that join and leave the platform, including nodes that are only available during time windows (for example, lab machines at night);
- three service classes: interactive, flexible (cheaper, and it gives way) and batch (asynchronous). Other deferred work, such as long transcriptions or video, may come later.

The guiding principle is **"configure before coding"**: every feature is first sought in a component's configuration; own code (the `nano` package) only glues components together and is kept small and bounded.

## 2. Components

| Component | Role |
|---|---|
| Caddy | Entry point and TLS |
| Keycloak | Identity: single sign-on, federated with the organization's identity provider |
| LiteLLM (open-source edition), with PostgreSQL and Redis | The single gateway for all model use: keys, teams, budgets, prices, aliases, rate limits and spend log |
| LibreChat | Web chat, with OpenID Connect against Keycloak |
| Chisel | Nodes: the outgoing tunnel through which the gateway reaches their engines |
| Komodo | Nodes: starting on them the engines that the administrator chooses (on trial) |
| Inference engines | vLLM, SGLang and llama.cpp (built-in recipes); any OpenAI-compatible engine can be added |
| Prometheus, Grafana, VictoriaLogs | Metrics, dashboards, alerts and logs |
| `nano` | The own glue code (Python), plus server-rendered web pages |

Component versions are pinned in the repository and updated deliberately (NFR-09).

## 3. Roles

| Role | Who |
|---|---|
| **Member** | A person who uses the chat or the API within one or more projects |
| **Owner** | A member who manages the people of a project |
| **Administrator** | Operates the platform: projects, models, nodes, prices |
| **Node provider** | Whoever runs a node (an operations team, a lab, a research group) |
| **Viewer** | Can read usage dashboards, without managing anything |

## 4. Requirements

Priorities: **Must**, **Should**, **Could**. Milestones are listed in section 6. Each OpenSpec change cites the requirement IDs it covers.

### 4.1 Identity and access (IDN)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| IDN-01 | Every person signs in with the organization's account through Keycloak, federated with an external identity provider (OIDC, SAML or LDAP), in every user-facing component, without being asked for the password again | Must | M1 |
| IDN-02 | No component limits the number of people that can sign in. Components whose single sign-on is limited without a commercial licence are used only by administrators, with local accounts (this applies to the LiteLLM admin UI) | Must | M1 |
| IDN-03 | Global roles `admin` and `viewer` are assigned in Keycloak | Must | M1 |
| IDN-04 | The email domains allowed to join are configurable | Should | M3 |
| IDN-05 | Disabling a person in Keycloak blocks all their API keys at the next check | Must | M3 |
| IDN-06 | Grafana uses the same single sign-on, restricted to `admin` (and `viewer` for dashboards) | Should | M6 |

### 4.2 Gateway and chat (GW)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| GW-01 | All model use (chat, API and deferred work) goes through LiteLLM with a LiteLLM key, so that it is counted against a budget | Must | M1 |
| GW-02 | The API is OpenAI-compatible, served under a single configurable base URL | Must | M1 |
| GW-03 | The chat (LibreChat) signs people in with OpenID Connect and calls LiteLLM with an internal key of each person, so that their spend is recorded under their name and limited by the budget of their personal project | Must | M1, M3 |
| GW-05 | Rate limits (requests and tokens per minute) per key and per team | Must | M1 |
| GW-06 | LiteLLM checks the budget before each request; a request over budget gets a clear error | Must | M1 |
| GW-07 | The usage log records who, which project, which model was requested and which deployment served it, and **never stores prompt or response content** (message and error logging disabled) | Must | M1 |
| GW-08 | Responses never expose internal addresses of the engines (the header with the deployment's base URL is removed) | Must | M2 |
| GW-09 | Gateway and engine metrics are exported to Prometheus | Must | M1 |
| GW-10 | Each deployment has a maximum number of parallel requests equal to the slots of its engine | Should | M2 |
| GW-11 | The user-facing pages show amounts in **credits**, the platform's unit, not in currency | Should | M3 |

### 4.3 Models and aliases (MOD)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| MOD-01 | Models are published under **aliases by use** (such as `llm-chat`, `llm-agent`, `llm-reasoning` and `llm-small`). Two aliases may point to the same model | Must | M2 |
| MOD-02 | Every model also has an **exact name** that can be requested directly and is never reused for a different model | Must | M2 |
| MOD-03 | A model under evaluation is published with the `-preview` suffix and granted only to the projects that test it | Should | M2 |
| MOD-06 | Models and aliases are managed in the LiteLLM interface. Changes are applied in place, without restarting it. A guide explains how to add, switch and retire a model; announcing it is done outside the platform | Must | M2 |
| MOD-10 | There are three **service classes**, with the same model name: **interactive**; **flexible** (`service_tier: "flex"`), synchronous, cheaper and with a lower priority; and **batch**, asynchronous (DEF-04), the cheapest and with the lowest priority. The price of each class is a configurable part of the normal one (50 % and 25 % by default) | Must | M2 (flexible), M5 (batch) |
| MOD-11 | A model has the same name on every node, and each request only goes to the ones that its project can use (see NOD-09) | Should | M4 |
| MOD-12 | Prices are set per exact model and inherited by its aliases | Should | M2 |
| MOD-13 | Embedding models are always referenced by their exact name | Should | M2 |

### 4.4 Inference engines (ENG)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| ENG-01 | The platform is **engine-agnostic**: any engine with an OpenAI-compatible API can be registered as a deployment of a model | Must | M2 |
| ENG-02 | Built-in, ready-to-use recipes (container image, parameters, health check) for **vLLM, SGLang and llama.cpp** | Must | M2 |
| ENG-03 | Recipes are **not tied to a specific GPU**: hardware-specific settings (memory fraction, context length, tensor parallelism, quantization, CPU-only mode) are parameters | Must | M2 |
| ENG-04 | vLLM and SGLang run with **priority scheduling**, so that inside the engine the flexible class yields to the interactive one, and the batch class to both (MOD-10). Nobody can choose the priority of a request in another way | Must | M2 |
| ENG-05 | llama.cpp can run on CPU only, with a small model, for development and continuous integration | Must | M1 |
| ENG-06 | Recipes for speech-to-text, text-to-speech and other media engines (for example Speaches or LocalAI) | Could | Later |

### 4.5 Projects, members and keys (PRJ)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| PRJ-01 | A **project** is a LiteLLM team, with its members, its budget and its spend. Its owners are in the metadata of the team | Must | M3 |
| PRJ-02 | Administrators create projects with a command, with their owners, a weekly budget, their models and their labels | Must | M3 |
| PRJ-03 | **Owners manage the members of their own project** on a page of the platform, and see nobody outside it. People who have never signed in can be invited | Must | M3 |
| PRJ-04 | Changes of members are immediate. Removing a member removes their keys for that project. A periodic check blocks the keys of people who are disabled in Keycloak | Must | M3 |
| PRJ-05 | **Shared budget:** the members of a project spend from the same budget, without a limit for each one. The owner can set a limit for a member | Must | M3 |
| PRJ-06 | Budgets renew weekly | Must | M3 |
| PRJ-07 | Keys can carry a short-window limit (for example, 5 hours) in addition to the weekly one | Should | M3 |
| PRJ-08 | A **keys page** (behind single sign-on) where each person sees their projects and creates (with name and expiry, shown only once) or revokes their own key in each of them | Must | M3 |
| PRJ-09 | On the keys page, owners see the week's spend of their project and of each member, without any content | Must | M3 |
| PRJ-10 | A warning threshold (for example, 80 % of the budget) | Should | M3 |
| PRJ-11 | A project with sensitive data only uses the nodes of trust, and the engines of the platform | Should | M4 |
| PRJ-12 | Project labels are metadata of the LiteLLM team | Could | M3 |
| PRJ-13 | Membership changes made on the page are written to the log, with who made them | Should | M3 |
| PRJ-14 | Everyone has a **personal project** with a weekly budget, used by the chat and by the API keys that they create in it. It is created when they arrive | Must | M3 |
| PRJ-15 | An owners' guide explains how to manage people and keys on the page | Must | M3 |

### 4.6 Nodes (NOD)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| NOD-01 | **First, a deciding test** of how nodes join: serving with no inbound connection and through Caddy, what happens to an in-flight request when a node is withdrawn, and the memory of the server. Done: see [the study](nodes-study.md) | Must | M4 |
| NOD-02 | Each node has its own password and opens **outbound connections only** (HTTPS/443), which only give the platform its engine, and give it nothing of the platform | Must | M4 |
| NOD-03 | An administrator can choose the engine and the model of a node from the platform, or the owner of the machine can bring their own | Must | M4 |
| NOD-04 | LiteLLM has one deployment for each model and node, only while the node can serve it; people and projects only see LiteLLM. An administrator approves each model of a node | Must | M4 |
| NOD-05 | **Time-windowed nodes:** before the window closes minus a margin, the node is withdrawn from the gateway, its in-flight requests end or a timeout passes, and its engine stops; when the window opens, the reverse. The holidays, in the options, count as a Sunday | Must | M4 |
| NOD-06 | The engines of time-windowed nodes are started **without automatic restart**, so that they do not come back when the machine is powered on outside the window | Must | M4 |
| NOD-07 | The password of a node can be changed, and a node can be removed | Should | M4 |
| NOD-08 | Nodes whose owners do not accept that the platform controls Docker join with their own engine, without privileges | Must | M4 |
| NOD-09 | The nodes that are not of trust are only for the projects that accept them (MOD-11, PRJ-11) | Should | M4 |
| NOD-10 | A node can be only for some projects, such as the one of its owner | Could | M4 |
| NOD-11 | Node and model state is visible to administrators | Should | M4 |
| NOD-12 | The owner of a machine goes first on it: they can take it back for their own programs and files, without cutting answers, and their own requests go first on their node | Should | M4 |

### 4.7 Deferred work (DEF)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| DEF-01 | Deferred work authenticates with the person's LiteLLM key, which is stored encrypted only while the work runs | Must | M5 |
| DEF-02 | A worker forwards each request to LiteLLM with the person's key and the batch class, and retries 429 responses with backoff; **every call is charged to the person's key when it runs**. How many requests can be sent at each moment is decided in one place | Must | M5 |
| DEF-03 | Long jobs are split and merged: long transcriptions (split on silences and merged), long speech synthesis, document batches (docling-serve), music (call the engine and wait). Video is done | Could | Later |
| DEF-04 | A **Batch API** compatible with OpenAI's (`/v1/files`, `/v1/batches`). The gateway's own batch execution is not used, because it depends on a non-open-source module | Must | M5 |
| DEF-05 | Deferred work **survives restarts** of the gateway and of the workers: completed parts are not repeated and pending parts continue | Must | M5 |
| DEF-06 | Deferred work can be held at peak hours, when the engine is busy (from its metrics; it matters most with llama.cpp, which has no priorities) or when fewer nodes are available, and nothing that would not finish is sent to a closing node | Should | M4 |
| DEF-07 | Results and files expire after 7 days | Must | M5 |
| DEF-08 | Cancelling stops pending and running tasks; what was already done is delivered and charged | Should | M5 |

### 4.8 Operations and documentation (OPS)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| OPS-01 | Backups of every database and object store (Keycloak, LiteLLM, batches), with a **tested restore** procedure | Must | M6 |
| OPS-02 | Grafana dashboards, alerts by email or webhook, and the logs of every service in one place (optional), which only who enters the machine can read | Must | M6 |
| OPS-03 | Guides in the repository: user, owner, administrator, operations and **deployment on any infrastructure** | Must | M1 (deployment), M6 (all) |
| OPS-04 | An upgrade of the platform does not interrupt it: the old version of each service finishes its answers next to the new one. Only what there is one of (the entry, the databases, the tunnel, a local engine) can stop for some seconds, when it changes | Must | M6 |
| OPS-05 | Third-party images are pinned by digest and upgraded after reviewing their advisories | Must | M1 |
| OPS-06 | The web chat is optional: the platform can be deployed without it, with only the API and the pages. The own code does not depend on the chat | Should | M3 (code), before the release (deployment) |

## 5. Non-functional requirements (NFR)

| ID | Requirement |
|---|---|
| NFR-01 | **Minimal own code.** Configuration first; the own code lives in the `nano` package, split into small modules with clear boundaries. A change that adds significant own code explains why configuration was not enough |
| NFR-02 | **Open source only.** Apache License 2.0 for the project. No feature may depend on a component's commercial or enterprise licence |
| NFR-03 | **Any infrastructure.** Deployed with Docker Compose on any Linux host, without Kubernetes; domain, certificates, identity provider and storage are configuration. Nodes need outbound connectivity only |
| NFR-04 | **Hardware-agnostic.** No assumption about a GPU model or vendor; the whole platform can run CPU-only for development and tests |
| NFR-05 | **Python** for all own code; **server-rendered HTML** for the own pages, with minimal JavaScript |
| NFR-06 | **Container images** for the own code, published to Docker Hub for `linux/amd64` and `linux/arm64` |
| NFR-07 | **English only** in the repository: code, documentation, commit messages and issues. The only exception is the translations of the user interface. No reference to any specific organization or deployment |
| NFR-08 | **Privacy:** no prompt or response content is stored by the platform outside the chat history and the deferred results, which expire; logs and usage records carry no content |
| NFR-09 | **Pinned versions** of every component, upgraded through a reviewed change with the integration tests passing against the new version |
| NFR-10 | **Tests:** unit tests; integration tests against real LiteLLM and Keycloak in containers and against fake OpenAI-compatible servers; end-to-end tests of the web pages; a GPU test suite, marked and run manually on a GPU machine. Every bug fix starts with a failing test |
| NFR-11 | **Visual style:** the own pages use the project's stylesheet and logo (copied once from the design they are based on, maintained here) |
| NFR-12 | **Secrets** never live in the repository; every secret is configuration |
| NFR-13 | **Deployable with one script.** Every release has a script that installs, upgrades and operates the platform with only Docker, without the repository. The configuration is chosen at the first start and persists on the machine: later starts and upgrades keep it |
| NFR-14 | **Languages:** the own pages are in English and Spanish, in the language of the browser unless the person chooses another. A new language is only one more file |

## 6. Milestones

| Milestone | Content | Acceptance |
|---|---|---|
| **M0. Foundation** | Repository, OpenSpec, continuous integration and delivery, development Compose, contribution rules | A pull request runs all checks; merging publishes images |
| **M1. Base: identity, gateway and chat** | IDN-01–03, GW-01–03, GW-05–07, GW-09, ENG-05, OPS-03 (deployment), OPS-05, NFR-13 | A person signs in with an external identity provider account, chats, and their spend appears in LiteLLM under their name |
| **M2. Models, aliases and priority** | MOD-01–03, MOD-06, MOD-10 (flexible), MOD-12–13, ENG-01–04, GW-08, GW-10 | Switching the model of an alias in place; with the engine full, a flexible request waits behind interactive ones (measured on a real vLLM) |
| **M3. Projects, members and keys** | PRJ-01–10, PRJ-12–15, IDN-04–05, GW-11 | An owner adds someone to their project, and that person creates a project key; the limit that the owner sets for a member is applied, and the project's spend stops at its budget |
| **M4. Nodes** | NOD-01–12, DEF-06, MOD-11, PRJ-11 | NOD-01 passes; a time-windowed node is drained and stopped at the end of its window without cutting in-flight requests |
| **M5. Deferred work** | DEF-01–02, DEF-04–05, DEF-07–08, MOD-10 (batch) | A 50,000-line batch completes and survives a gateway restart; each call is charged to the person's key. Developed together with M2 |
| **M6. Operations and documentation** | OPS-01–04, IDN-06 | Restore from backup tested; all guides published |

## 7. Out of scope

queve-nano deliberately does **not** provide the following, because each would need substantial own code:

- an admission queue with a bounded wait and a "service busy" answer (requests are rejected with 429 when a deployment is full);
- fair ordering of deferred work between projects (deferred work runs in arrival order);
- a single quota with reservation for interactive and deferred work;
- project priorities and reserved time slots (for example, for exams);
- delegated tokens so that services spend from a person's quota;
- a separate chat history per project;
- isolation of lent machines from the platform when the platform controls their Docker (NOD-08 is the alternative);
- calibration of each model on each node against a service-level objective;
- automatic notification of alias changes to the affected people (announced outside the platform).

## 8. Open questions

- Whether non-technical owners can manage their members in the Keycloak admin console, and whether a person who has never signed in can be added (M3; tested with a real owner before the milestone is accepted).
- Whether the control of Komodo over the nodes is acceptable, or an agent of our own is needed (M4).
