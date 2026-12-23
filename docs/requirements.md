# queve-nano — Product requirements

*This document is the only source of the requirements. OpenSpec changes cite the IDs they cover, and a change of scope edits this document in the same pull request.*

## 1. Purpose

queve-nano is an **AI gateway with budgets for a whole community** (for example, a university, a research centre or a company), built from existing open-source components with **the minimum amount of own code**. It offers:

- a web chat and an OpenAI-compatible API, with single sign-on against the organization's identity provider;
- API keys per person and per project, with a weekly budget;
- models published under stable **aliases by use**, with a managed life cycle;
- GPU and CPU nodes that join and leave the platform, including nodes that are only available during time windows (for example, lab machines at night);
- optionally, deferred work: LLM batches, long transcriptions, speech, video, music and document conversion.

The guiding principle is **"configure before coding"**: every feature is first sought in a component's configuration; own code (the `nano` package) only glues components together and is kept small and bounded.

## 2. Components

| Component | Role |
|---|---|
| Caddy | Entry point and TLS |
| Keycloak | Identity: federation with the organization's identity provider, one group per project |
| LiteLLM (open-source edition), with PostgreSQL and Redis | The single gateway for all model use: keys, teams, budgets, prices, aliases, rate limits and spend log |
| LibreChat | Web chat, with OpenID Connect against Keycloak |
| GPUStack | Nodes: workers in tunnel mode, placement by labels, scheduled scaling |
| Headscale | Private overlay network for nodes that must not run a privileged worker |
| Inference engines | vLLM, SGLang and llama.cpp (built-in recipes); any OpenAI-compatible engine can be added |
| Celery with Valkey, docling-serve, MinIO | Deferred work that is not an LLM batch (optional milestone) |
| Prometheus, Grafana, GlitchTip | Metrics, dashboards and error tracking |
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
| IDN-05 | Disabling a person in Keycloak blocks all their API keys at the next synchronization | Must | M3 |
| IDN-06 | Grafana and GlitchTip use the same single sign-on, restricted to `admin` (and `viewer` for dashboards) | Should | M6 |

### 4.2 Gateway and chat (GW)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| GW-01 | All model use (chat, API and deferred work) goes through LiteLLM with a LiteLLM key, so that it is counted against a budget | Must | M1 |
| GW-02 | The API is OpenAI-compatible, served under a single configurable base URL | Must | M1 |
| GW-03 | The chat (LibreChat) signs people in with OpenID Connect and calls LiteLLM with a shared key, sending the person as end user, so that each person's spend is recorded under their name and limited by a personal budget | Must | M1 |
| GW-04 | Optionally, a person can paste a project key in the chat so that the chat spends from that project | Could | M3 |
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
| MOD-01 | Models are published under **aliases by use** (default set: `llm-chat`, `llm-agent`, `llm-reasoning`, `llm-small`; configurable). Two aliases may point to the same model | Must | M2 |
| MOD-02 | Every model also has an **exact name** that can be requested directly and is never reused for a different model | Must | M2 |
| MOD-03 | A model under evaluation is published with the `-preview` suffix and offered only to the projects that test it | Should | M2 |
| MOD-04 | The source of truth for models and aliases is a `models.yaml` file in git (with dates), so that git provides the history and the audit trail | Must | M2 |
| MOD-05 | A command applies `models.yaml` through the LiteLLM admin API, with these operations: **announce** (creates `<alias>-next` pointing to the upcoming model), **switch** (changes the model of an alias immediately; can be rolled back), **promote** (turns a `-preview` model into a final one, keeping the old name as a hidden alias for 14 days and rewriting the keys and teams that named it) and **retire** (sets the retirement date and the successor; on that date the deployment is removed) | Must | M2 |
| MOD-06 | Alias changes are applied in place, without restarting LiteLLM | Must | M2 |
| MOD-07 | A request to a retired name gets **404 with the name of its successor** (LiteLLM hook) | Must | M2 |
| MOD-08 | Teams that are granted an alias are also granted its exact model, and the command keeps both in step on every switch and promotion (the previous exact model is removed 30 days after a switch) | Must | M2 |
| MOD-09 | A static **models page** is generated from `models.yaml`: what each alias points to, its capabilities, the upcoming changes and the retirements. Retirements are announced there; the gateway's automatic deprecation emails stay disabled by default | Must | M2 |
| MOD-10 | Each alias has a **deferred twin** (default suffix `-batch`) with the deferred price and a lower request priority (see ENG-04) | Must | M2 |
| MOD-11 | Models served on nodes of a lower trust class are published under their own alias twin (configurable suffix), so that access can be granted per trust class (see NOD-09) | Should | M4 |
| MOD-12 | Prices are set per exact model and inherited by its aliases. The `apply` command refuses to publish a model without a price | Should | M2 |
| MOD-13 | Embedding models are always referenced by their exact name | Should | M2 |

### 4.4 Inference engines (ENG)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| ENG-01 | The platform is **engine-agnostic**: any engine with an OpenAI-compatible API can be registered as a deployment of a model | Must | M2 |
| ENG-02 | Built-in, ready-to-use recipes (container image, parameters, health check) for **vLLM, SGLang and llama.cpp** | Must | M2 (vLLM, llama.cpp), M4 (SGLang) |
| ENG-03 | Recipes are **not tied to a specific GPU**: hardware-specific settings (memory fraction, context length, tensor parallelism, quantization, CPU-only mode) are parameters | Must | M2 |
| ENG-04 | vLLM and SGLang run with **priority scheduling**; interactive requests carry no priority and deferred requests (the `-batch` twins) carry a lower one, so that deferred work yields to interactive work inside the engine | Must | M2 |
| ENG-05 | llama.cpp can run on CPU only, with a small model, for development and continuous integration | Must | M1 |
| ENG-06 | Recipes for speech-to-text, text-to-speech and other media engines (for example Speaches or LocalAI) | Could | M5 |

### 4.5 Projects, members and keys (PRJ)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| PRJ-01 | A **project** is a Keycloak group (`/projects/<id>`) with an `owners` subgroup, and a LiteLLM team | Must | M3 |
| PRJ-02 | Administrators create projects (with a command or a page), with a weekly budget, its models and its labels | Must | M3 |
| PRJ-03 | **Owners manage the members of their own project** in the Keycloak admin console, restricted to their group by fine-grained admin permissions; the permissions are created with the project | Must | M3 |
| PRJ-04 | A periodic **synchronization** carries groups to teams: creates and removes teams and members, and blocks the keys of people who are disabled. Removing a member removes their keys for that team | Must | M3 |
| PRJ-05 | **Budget sharing with a margin:** each member's limit = project budget × margin ÷ number of members (minimum 1 credit), recomputed at each synchronization | Must | M3 |
| PRJ-06 | Budgets renew weekly | Must | M3 |
| PRJ-07 | Keys can carry a short-window limit (for example, 5 hours) in addition to the weekly one | Should | M3 |
| PRJ-08 | A **keys page** (behind single sign-on) where each person sees their projects and creates (with name and expiry, shown only once) or revokes their own key in each of them | Must | M3 |
| PRJ-09 | On the keys page, owners see the week's spend of their project and of each member, without any content | Must | M3 |
| PRJ-10 | A warning threshold (for example, 80 % of the budget) | Should | M3 |
| PRJ-11 | Each project has a **sensitivity**; the synchronization grants each team only the model groups allowed for its sensitivity | Should | M4 |
| PRJ-12 | Project labels are Keycloak group attributes | Could | M3 |
| PRJ-13 | Membership changes are audited through Keycloak admin events | Should | M3 |
| PRJ-14 | A personal budget for API use without a project | Could | M3 |
| PRJ-15 | An owners' guide explains how to manage people in the Keycloak console | Must | M3 |

### 4.6 Nodes (NOD)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| NOD-01 | **First, a deciding test:** that a GPUStack worker in tunnel mode serves with no inbound connection and through Caddy; what happens to an in-flight request when the worker goes into maintenance or its replicas are scaled down; and the server's memory use. If it fails, nodes join through the overlay network (NOD-08) | Must | M4 |
| NOD-02 | Nodes register with a registration token and open **outbound connections only** (HTTPS/443) | Must | M4 |
| NOD-03 | Nodes carry **labels**; each model deployment has a label selector | Must | M4 |
| NOD-04 | LiteLLM has one deployment per model pointing to GPUStack's OpenAI-compatible API, with its own key; people and projects only see LiteLLM | Must | M4 |
| NOD-05 | **Time-windowed nodes:** deployments for them scale on a schedule (cron); a script, before the window closes minus a margin, puts the worker into maintenance, scales its replicas to zero, waits until in-flight requests reach zero or a timeout, and stops the worker; when the window opens, the reverse. Non-working days come from a calendar file | Must | M4 |
| NOD-06 | Workers on time-windowed nodes are started **without automatic restart**, so that they do not come back when the machine is powered on outside the window | Must | M4 |
| NOD-07 | The registration token is rotated after a batch of nodes has been enrolled | Should | M4 |
| NOD-08 | Nodes whose owners do not accept a privileged worker join through the **overlay network** (Headscale), run their engine from a recipe, and are registered in LiteLLM as deployments | Should | M4 |
| NOD-09 | Models served on lower-trust nodes are only available to projects whose sensitivity allows them (MOD-11, PRJ-11) | Should | M4 |
| NOD-10 | A node provider can keep a node private to their own project (a model group granted only to that team) | Could | M4 |
| NOD-11 | Node and model state is visible to administrators (GPUStack UI and dashboards) | Should | M4 |

### 4.7 Deferred work (DEF) — optional milestone

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| DEF-01 | A deferred API: submit, status, result, cancel, with completion notice by webhook (signed) and email. It authenticates with the person's LiteLLM key and stores it encrypted to run the work | Must (if M5) | M5 |
| DEF-02 | Tasks run with Celery: a generic **call** task forwards the request to LiteLLM with the person's key and the `-batch` twin, and retries 429 responses with backoff; **every call is charged to the person's key when it runs** | Must (if M5) | M5 |
| DEF-03 | Long jobs are split and merged: long transcriptions (split on silences and merged), long speech synthesis, document batches (docling-serve), video and music (call the engine and wait) | Should | M5 |
| DEF-04 | A minimal **Batch API** (`/v1/files`, `/v1/batches`) built on those tasks. The gateway's own batch execution is not used, because it depends on a non-open-source module | Must (if M5) | M5 |
| DEF-05 | Deferred work **survives restarts** of the gateway and of the workers: completed parts are not repeated and pending parts continue | Must (if M5) | M5 |
| DEF-06 | A queue for time-windowed nodes that does not take a task that would not finish before the window closes (using a table of expected durations) | Should | M5 |
| DEF-07 | Results and files expire after 7 days (MinIO lifecycle) | Must (if M5) | M5 |
| DEF-08 | Cancelling stops pending and running tasks; what was already done is delivered and charged | Should | M5 |

### 4.8 Operations and documentation (OPS)

| ID | Requirement | Priority | Milestone |
|---|---|---|---|
| OPS-01 | Backups of every database and object store (Keycloak, LiteLLM, GPUStack, MinIO), with a **tested restore** procedure | Must | M6 |
| OPS-02 | Grafana dashboards, alerts and error tracking (GlitchTip) | Must | M6 |
| OPS-03 | Guides in the repository: user, owner, administrator, operations and **deployment on any infrastructure** | Must | M1 (deployment), M6 (all) |
| OPS-04 | A procedure to upgrade LiteLLM without losing in-flight work | Must | M6 |
| OPS-05 | Third-party images are pinned by digest and upgraded after reviewing their advisories | Must | M1 |

## 5. Non-functional requirements (NFR)

| ID | Requirement |
|---|---|
| NFR-01 | **Minimal own code.** Configuration first; the own code lives in the `nano` package, split into small modules with clear boundaries. A change that adds significant own code explains why configuration was not enough |
| NFR-02 | **Open source only.** Apache License 2.0 for the project. No feature may depend on a component's commercial or enterprise licence |
| NFR-03 | **Any infrastructure.** Deployed with Docker Compose on any Linux host, without Kubernetes; domain, certificates, identity provider and storage are configuration. Nodes need outbound connectivity only |
| NFR-04 | **Hardware-agnostic.** No assumption about a GPU model or vendor; the whole platform can run CPU-only for development and tests |
| NFR-05 | **Python** for all own code; **server-rendered HTML** for the own pages, with minimal JavaScript |
| NFR-06 | **Container images** for the own code, published to Docker Hub for `linux/amd64` and `linux/arm64` |
| NFR-07 | **English only** in the repository: code, user interface, documentation, commit messages and issues. No reference to any specific organization or deployment |
| NFR-08 | **Privacy:** no prompt or response content is stored by the platform outside the chat history and the deferred results, which expire; logs and usage records carry no content |
| NFR-09 | **Pinned versions** of every component, upgraded through a reviewed change with the integration tests passing against the new version |
| NFR-10 | **Tests:** unit tests; integration tests against real LiteLLM, Keycloak (and GPUStack) in containers and against fake OpenAI-compatible servers; end-to-end tests of the web pages; a GPU test suite, marked and run manually on a GPU machine. Every bug fix starts with a failing test |
| NFR-11 | **Visual style:** the own pages use the project's stylesheet (copied once from the design it is based on, maintained here) |
| NFR-12 | **Secrets** never live in the repository; every secret is configuration |
| NFR-13 | **Deployable from Docker Hub.** Every release publishes its Compose file on Docker Hub, and it can be deployed from there without the repository. The configuration is chosen at the first start and persists on the machine: later starts and upgrades keep it |

## 6. Milestones

| Milestone | Content | Acceptance |
|---|---|---|
| **M0. Foundation** | Repository, OpenSpec, continuous integration and delivery, development Compose, contribution rules | A pull request runs all checks; merging publishes images |
| **M1. Base: identity, gateway and chat** | IDN-01–03, GW-01–03, GW-05–07, GW-09, ENG-05, OPS-03 (deployment), OPS-05, NFR-13 | A person signs in with an external identity provider account, chats, and their spend appears in LiteLLM under their name |
| **M2. Models, aliases and priority** | MOD-01–10, MOD-12–13, ENG-01–04, GW-08, GW-10 | Switching the model of an alias in place; a retired name answers with its successor; with the engine full, a `-batch` request waits behind interactive ones (measured on a real vLLM) |
| **M3. Projects, members and keys** | PRJ-01–10, PRJ-12–15, IDN-04–05, GW-04, GW-11 | An owner adds someone to their group; after the next synchronization that person creates a project key; member limits are recomputed and the project's spend stops at its budget |
| **M4. Nodes** | NOD-01–11, MOD-11, PRJ-11, ENG-02 (SGLang) | NOD-01 passes; a time-windowed node is drained and stopped at the end of its window without cutting in-flight requests |
| **M5. Deferred work (optional)** | DEF-01–08, ENG-06 | A 50,000-line batch completes and survives a gateway restart; a 3-hour transcription is split and merged; nothing that would not finish is sent to a closing node; each call is charged to the person's key |
| **M6. Operations and documentation** | OPS-01–04, IDN-06 | Restore from backup tested; all guides published |

## 7. Out of scope

queve-nano deliberately does **not** provide the following, because each would need substantial own code:

- an admission queue with a bounded wait and a "service busy" answer (requests are rejected with 429 when a deployment is full);
- fair ordering of deferred work between projects (deferred work runs in arrival order);
- a single quota with reservation for interactive and deferred work;
- project priorities and reserved time slots (for example, for exams);
- delegated tokens so that services spend from a person's quota;
- a separate chat history per project;
- isolation of lent machines from the platform when they run the GPUStack worker (it is privileged; NOD-08 is the alternative);
- absolute priority of a node's owner over other users;
- calibration of each model on each node against a service-level objective;
- automatic notification of alias changes to the affected people (announced on the models page).

## 8. Open questions

- Whether non-technical owners can manage their members in the Keycloak admin console, and whether a person who has never signed in can be added (M3; tested with a real owner before the milestone is accepted).
- Whether GPUStack's tunnel mode passes NOD-01 (M4).
- Whether deferred work (M5) is included.
