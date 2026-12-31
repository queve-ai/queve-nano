# Requirements, and what is done

These are the requirements with which queve-nano was designed at the beginning, and the few that were added later. Each one says if it is done, and the issues
where it was done, with their pull requests.

**87 are done ✅, and 2 are partly done 🟡.** What is left:

| ID | What is left | Issue |
|---|---|---|
| IDN-01, NFR-03 | A production deployment, with a public name and the identity provider of an organization, has not been tested. Of the external providers, the installer only configures OpenID Connect, and not SAML or LDAP | [#233](https://github.com/queve-ai/queve-nano/issues/233) |

This page says **what was asked for**. How the platform behaves today is in the [specifications](https://github.com/queve-ai/queve-nano/tree/main/openspec/specs), and the reasons of each change, in
[their history](https://github.com/queve-ai/queve-nano/tree/main/openspec/changes/archive).

> [!NOTE]
> For who develops: this page is the only source of the requirements. An OpenSpec change cites the IDs that it covers. A change of scope edits this page in the same pull request, and
> so does a change that finishes a requirement.

## 1. Purpose

queve-nano is a **local AI platform, that shares the compute of different GPUs among many people** (for example, those of a university, a research centre or a company), each one with a budget. It is built from existing open-source components with **the minimum amount of own code**. It offers:

- a web chat and an OpenAI-compatible API, with single sign-on against the organization's identity provider;
- API keys per person and per project, with a weekly budget;
- models published under stable **aliases by use**, with a managed life cycle;
- GPU and CPU nodes that join and leave the platform, including nodes that are only available during time windows (for example, lab machines at night);
- three service classes: interactive, flexible (cheaper, and it gives way) and batch (asynchronous).

The guiding principle is **"configure before coding"**: every feature is first sought in a component's configuration; own code only glues components together and is kept small and bounded.

## 2. Components

| Component | Role |
|---|---|
| Caddy | Entry point and TLS |
| Keycloak | Identity: single sign-on, federated with the organization's identity provider |
| LiteLLM (open-source edition), with PostgreSQL and Redis | The single gateway for all model use: keys, teams, budgets, prices, aliases, rate limits and spend log |
| LibreChat | Web chat, with OpenID Connect against Keycloak |
| Chisel | Nodes: the outgoing tunnel through which the gateway reaches their engines |
| Komodo | Nodes: starting on them the engines that the administrator chooses |
| Inference engines | vLLM, SGLang and llama.cpp (built-in recipes); any OpenAI-compatible engine can be added |
| Prometheus, Grafana, VictoriaLogs | Metrics, dashboards, alerts and logs |
| Own code | What joins them (Python), plus server-rendered web pages: see the [code overview](code-overview.md) |

Component versions are pinned in the repository and updated deliberately (NFR-09).

## 3. Roles

| Role | Who |
|---|---|
| **Owner** | Who manages the people of a project |
| **Editor** | Who works in a project with its owners, and creates keys |
| **Consumer** | Who only uses what a project offers. They can be thousands |
| **Administrator** | Operates the platform: projects, models, nodes, prices |
| **Node provider** | Whoever runs a node (an operations team, a lab, a research group) |
| **Viewer** | Can read usage dashboards, without managing anything |

## 4. Requirements

Priorities: **Must**, **Should**, **Could**. Status: ✅ done, 🟡 partly.

### 4.1 Identity and access (IDN)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| IDN-01 | Every person signs in with the organization's account through Keycloak, federated with an external identity provider (OIDC, SAML or LDAP), in every user-facing component, without being asked for the password again | Must | 🟡 | [#27](https://github.com/queve-ai/queve-nano/issues/27) · [#233](https://github.com/queve-ai/queve-nano/issues/233) |
| IDN-02 | No component limits the number of people that can sign in. Components whose single sign-on is limited without a commercial licence are used only by administrators, with local accounts (this applies to the LiteLLM admin UI) | Must | ✅ | [#27](https://github.com/queve-ai/queve-nano/issues/27) |
| IDN-03 | Global roles `admin` and `viewer` are assigned in Keycloak | Must | ✅ | [#27](https://github.com/queve-ai/queve-nano/issues/27) |
| IDN-04 | The email domains allowed to join are configurable | Should | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) · [#51](https://github.com/queve-ai/queve-nano/issues/51) |
| IDN-05 | Disabling a person in Keycloak blocks all their API keys at the next check | Must | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) · [#67](https://github.com/queve-ai/queve-nano/issues/67) |
| IDN-06 | Grafana uses the same single sign-on, restricted to `admin` (and `viewer` for dashboards) | Should | ✅ | [#127](https://github.com/queve-ai/queve-nano/issues/127) |

### 4.2 Gateway and chat (GW)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| GW-01 | All model use (chat, API and deferred work) goes through LiteLLM with a LiteLLM key, so that it is counted against a budget | Must | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) |
| GW-02 | The API is OpenAI-compatible, served under a single configurable base URL | Must | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) |
| GW-03 | The chat (LibreChat) signs people in with OpenID Connect and calls LiteLLM with an internal key of each person, so that their spend is recorded under their name and limited by the budget of their personal project | Must | ✅ | [#28](https://github.com/queve-ai/queve-nano/issues/28) · [#71](https://github.com/queve-ai/queve-nano/issues/71) |
| GW-05 | Rate limits (requests and tokens per minute) per key and per team | Must | ✅ | [#26](https://github.com/queve-ai/queve-nano/issues/26) |
| GW-06 | LiteLLM checks the budget before each request; a request over budget gets a clear error | Must | ✅ | [#26](https://github.com/queve-ai/queve-nano/issues/26) |
| GW-07 | The usage log records who, which project, which model was requested and which deployment served it, and **never stores prompt or response content** (message and error logging disabled) | Must | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) |
| GW-08 | Responses never expose internal addresses of the engines (the header with the deployment's base URL is removed) | Must | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| GW-09 | Gateway and engine metrics are exported to Prometheus | Must | ✅ | [#29](https://github.com/queve-ai/queve-nano/issues/29) |
| GW-10 | Each deployment has a maximum number of parallel requests equal to the slots of its engine | Should | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| GW-11 | The user-facing pages show amounts in **credits**, the platform's unit, not in currency | Should | ✅ | [#51](https://github.com/queve-ai/queve-nano/issues/51) |
| GW-12 | Whoever only has a key can know, without asking an administrator, what the platform offers, if the key works and what is left of it | Should | ✅ | [PR #223](https://github.com/queve-ai/queve-nano/pull/223) · [PR #231](https://github.com/queve-ai/queve-nano/pull/231) |

### 4.3 Models and aliases (MOD)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| MOD-01 | Models are published under **aliases by use** (such as `llm-chat`, `llm-agent`, `llm-reasoning` and `llm-small`). Two aliases may point to the same model | Must | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-02 | Every model also has an **exact name** that can be requested directly and is never reused for a different model | Must | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-03 | A model under evaluation is published with the `-preview` suffix and granted only to the projects that test it | Should | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-06 | Models and aliases are managed in the LiteLLM interface. Changes are applied in place, without restarting it. A guide explains how to add, switch and retire a model; announcing it is done outside the platform | Must | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-10 | There are three **service classes**, with the same model name: **interactive**; **flexible** (`service_tier: "flex"`), synchronous, cheaper and with a lower priority; and **batch**, asynchronous (DEF-04), the cheapest and with the lowest priority. The price of each class is a configurable part of the normal one (50 % and 25 % by default) | Must | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) · [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| MOD-11 | A model has the same name on every node, and each request only goes to the ones that its project can use (see NOD-09) | Should | ✅ | [#103](https://github.com/queve-ai/queve-nano/issues/103) |
| MOD-12 | Prices are set per exact model and inherited by its aliases | Should | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-13 | Embedding models are always referenced by their exact name | Should | ✅ | [#50](https://github.com/queve-ai/queve-nano/issues/50) |
| MOD-14 | Users and applications can know what each model is for, what it can do and what it costs, also of an alias, and what is not known | Should | ✅ | [#244](https://github.com/queve-ai/queve-nano/issues/244) |

### 4.4 Inference engines (ENG)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| ENG-01 | The platform is **engine-agnostic**: any engine with an OpenAI-compatible API can be registered as a deployment of a model | Must | ✅ | [#57](https://github.com/queve-ai/queve-nano/issues/57) |
| ENG-02 | Built-in, ready-to-use recipes (container image, parameters, health check) for **vLLM, SGLang and llama.cpp** | Must | ✅ | [#57](https://github.com/queve-ai/queve-nano/issues/57) |
| ENG-03 | Recipes are **not tied to a specific GPU**: hardware-specific settings (memory fraction, context length, tensor parallelism, quantization, CPU-only mode) are parameters | Must | ✅ | [#57](https://github.com/queve-ai/queve-nano/issues/57) |
| ENG-04 | vLLM and SGLang run with **priority scheduling**, so that inside the engine the flexible class yields to the interactive one, and the batch class to both (MOD-10). Nobody can choose the priority of a request in another way | Must | ✅ | [#57](https://github.com/queve-ai/queve-nano/issues/57) |
| ENG-05 | llama.cpp can run on CPU only, with a small model, for development and continuous integration | Must | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) |
| ENG-06 | Recipes for speech-to-text, text-to-speech and other media engines (for example Speaches or LocalAI) | Could | ✅ | [#144](https://github.com/queve-ai/queve-nano/issues/144) · [#148](https://github.com/queve-ai/queve-nano/issues/148) |

### 4.5 Projects, people and keys (PRJ)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| PRJ-01 | A **project** is a LiteLLM team, with its budget, its models and its spend. Its people and their roles are in the database of the platform | Must | ✅ | [#67](https://github.com/queve-ai/queve-nano/issues/67) · [#283](https://github.com/queve-ai/queve-nano/issues/283) |
| PRJ-02 | Administrators create projects with a command, with their owners, a weekly budget, their models and their labels | Must | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) |
| PRJ-03 | **Owners manage the people of their own project, with three roles**: owner, editor and consumer, on a page of the platform, and see nobody outside it. People who have never signed in can be invited | Must | ✅ | [#77](https://github.com/queve-ai/queve-nano/issues/77) |
| PRJ-04 | Changes of people are immediate. Removing somebody removes their keys for that project. A periodic check blocks the keys of people who are disabled in Keycloak | Must | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) · [#67](https://github.com/queve-ai/queve-nano/issues/67) |
| PRJ-05 | **Shared budget:** the people of a project spend from the same budget. An owner can set one limit for each consumer, and another one for anybody. It counts all that the person spends there, whatever they use | Must | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) · [#77](https://github.com/queve-ai/queve-nano/issues/77) · [#283](https://github.com/queve-ai/queve-nano/issues/283) |
| PRJ-06 | Budgets renew weekly | Must | ✅ | [#64](https://github.com/queve-ai/queve-nano/issues/64) |
| PRJ-07 | Keys can carry a short-window limit (for example, 5 hours) in addition to the weekly one | Should | ✅ | [#236](https://github.com/queve-ai/queve-nano/issues/236) |
| PRJ-08 | A **keys page** (behind single sign-on) where each person sees their projects and creates (with name and expiry, shown only once) or revokes their own key in each of them | Must | ✅ | [#73](https://github.com/queve-ai/queve-nano/issues/73) · [#75](https://github.com/queve-ai/queve-nano/issues/75) |
| PRJ-09 | On the keys page, owners see the week's spend of their project and of each person, without any content | Must | ✅ | [#77](https://github.com/queve-ai/queve-nano/issues/77) |
| PRJ-10 | A warning threshold (for example, 80 % of the budget) | Should | ✅ | [#73](https://github.com/queve-ai/queve-nano/issues/73) · [#51](https://github.com/queve-ai/queve-nano/issues/51) |
| PRJ-11 | A project with sensitive data only uses the nodes of trust, and the engines of the platform | Should | ✅ | [#103](https://github.com/queve-ai/queve-nano/issues/103) |
| PRJ-12 | Project labels are metadata of the LiteLLM team | Could | ✅ | [#67](https://github.com/queve-ai/queve-nano/issues/67) |
| PRJ-13 | Changes of people made on the page are written to the log, with who made them | Should | ✅ | [#67](https://github.com/queve-ai/queve-nano/issues/67) · [#77](https://github.com/queve-ai/queve-nano/issues/77) |
| PRJ-14 | Everyone has a **personal project** with a weekly budget, used by the chat and by the API keys that they create in it. It is created when they arrive | Must | ✅ | [#71](https://github.com/queve-ai/queve-nano/issues/71) |
| PRJ-15 | An owners' guide explains how to manage people and keys on the page | Must | ✅ | [#51](https://github.com/queve-ai/queve-nano/issues/51) |
| PRJ-16 | A registered application can spend in the name of who has signed in to it, only in the projects that the administrator allows, and with the budgets and limits of that person | Should | ✅ | [#238](https://github.com/queve-ai/queve-nano/issues/238) |

### 4.6 Nodes (NOD)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| NOD-01 | **First, a deciding test** of how nodes join: serving with no inbound connection and through Caddy, what happens to an in-flight request when a node is withdrawn, and the memory of the server. Done: see [the study](nodes-study.md) | Must | ✅ | [#88](https://github.com/queve-ai/queve-nano/issues/88) |
| NOD-02 | Each node has its own password and opens **outbound connections only** (HTTPS/443), which only give the platform its engine, and give it nothing of the platform | Must | ✅ | [#90](https://github.com/queve-ai/queve-nano/issues/90) |
| NOD-03 | An administrator can choose the engine and the model of a node from the platform, or the owner of the machine can bring their own | Must | ✅ | [#91](https://github.com/queve-ai/queve-nano/issues/91) |
| NOD-04 | LiteLLM has one deployment for each model and node, only while the node can serve it; people and projects only see LiteLLM. An administrator approves each model of a node | Must | ✅ | [#90](https://github.com/queve-ai/queve-nano/issues/90) |
| NOD-05 | **Time-windowed nodes:** before the window closes minus a margin, the node is withdrawn from the gateway, its in-flight requests end or a timeout passes, and its engine stops; when the window opens, the reverse. The holidays, in the options, count as a Sunday | Must | ✅ | [#101](https://github.com/queve-ai/queve-nano/issues/101) |
| NOD-06 | The engines of time-windowed nodes are started **without automatic restart**, so that they do not come back when the machine is powered on outside the window | Must | ✅ | [#101](https://github.com/queve-ai/queve-nano/issues/101) |
| NOD-07 | The password of a node can be changed, and a node can be removed | Should | ✅ | [#90](https://github.com/queve-ai/queve-nano/issues/90) |
| NOD-08 | Nodes whose owners do not accept that the platform controls Docker join with their own engine, without privileges | Must | ✅ | [#90](https://github.com/queve-ai/queve-nano/issues/90) |
| NOD-09 | The nodes that are not of trust are only for the projects that accept them (MOD-11, PRJ-11) | Should | ✅ | [#103](https://github.com/queve-ai/queve-nano/issues/103) |
| NOD-10 | A node can be only for some projects, such as the one of its owner | Could | ✅ | [#103](https://github.com/queve-ai/queve-nano/issues/103) |
| NOD-11 | Node and model state is visible to administrators | Should | ✅ | [#104](https://github.com/queve-ai/queve-nano/issues/104) |
| NOD-12 | The owner of a machine goes first on it: they can take it back for their own programs and files, without cutting answers, and their own requests go first on their node | Should | ✅ | [#100](https://github.com/queve-ai/queve-nano/issues/100) |

### 4.7 Deferred work (DEF)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| DEF-01 | Deferred work authenticates with the person's LiteLLM key, which is stored encrypted only while the work runs | Must | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| DEF-02 | A worker forwards each request to LiteLLM with the person's key and the batch class, and retries 429 responses with backoff; **every call is charged to the person's key when it runs**. How many requests can be sent at each moment is decided in one place | Must | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| DEF-03 | A batch can also make images, speech, music and video, and transcribe recordings | Could | ✅ | [#144](https://github.com/queve-ai/queve-nano/issues/144) · [#153](https://github.com/queve-ai/queve-nano/issues/153) |
| DEF-04 | A **Batch API** compatible with OpenAI's (`/v1/files`, `/v1/batches`). The gateway's own batch execution is not used, because it depends on a non-open-source module | Must | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| DEF-05 | Deferred work **survives restarts** of the gateway and of the workers: completed parts are not repeated and pending parts continue | Must | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| DEF-06 | Deferred work can be held at peak hours, when the engine is busy (from its metrics; it matters most with llama.cpp, which has no priorities) or when fewer nodes are available, and nothing that would not finish is sent to a closing node | Should | ✅ | [#102](https://github.com/queve-ai/queve-nano/issues/102) |
| DEF-07 | Results and files expire after 7 days | Must | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| DEF-08 | Cancelling stops pending and running tasks; what was already done is delivered and charged | Should | ✅ | [#56](https://github.com/queve-ai/queve-nano/issues/56) |

### 4.8 Operations and documentation (OPS)

| ID | Requirement | Priority | Status | Issues |
|---|---|---|---|---|
| OPS-01 | Backups of every database and object store (Keycloak, LiteLLM, batches), with a **tested restore** procedure | Must | ✅ | [#81](https://github.com/queve-ai/queve-nano/issues/81) |
| OPS-02 | Grafana dashboards, alerts by email or webhook, and the logs of every service in one place (optional), which only who enters the machine can read | Must | ✅ | [#127](https://github.com/queve-ai/queve-nano/issues/127) · [#176](https://github.com/queve-ai/queve-nano/issues/176) · [#182](https://github.com/queve-ai/queve-nano/issues/182) |
| OPS-03 | Guides in the repository: user, owner, administrator, operations and **deployment on any infrastructure** | Must | ✅ | [#30](https://github.com/queve-ai/queve-nano/issues/30) · [#121](https://github.com/queve-ai/queve-nano/issues/121) |
| OPS-04 | An upgrade of the platform does not interrupt it: the old version of each service finishes its answers next to the new one. Only what there is one of (the entry, the databases, the tunnel, a local engine) can stop for some seconds, when it changes | Must | ✅ | [#190](https://github.com/queve-ai/queve-nano/issues/190) |
| OPS-05 | Third-party images are pinned by digest and upgraded after reviewing their advisories | Must | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) |
| OPS-06 | The web chat is optional: the platform can be deployed without it, with only the API and the pages. The own code does not depend on the chat | Should | ✅ | [#69](https://github.com/queve-ai/queve-nano/issues/69) |
| OPS-07 | The platform has **three editions**, and each one has everything of the previous one: *Models API*, *Web admin* and *AI services*. What an edition does not have is neither installed nor running | Must | ✅ | [#218](https://github.com/queve-ai/queve-nano/issues/218) |

## 5. Non-functional requirements (NFR)

| ID | Requirement | Status | Issues |
|---|---|---|---|
| NFR-01 | **Minimal own code.** Configuration first; the own code is split into small packages with clear boundaries. A change that adds significant own code explains why configuration was not enough | ✅ | [#107](https://github.com/queve-ai/queve-nano/issues/107) |
| NFR-02 | **Open source only.** Apache License 2.0 for the project. No feature may depend on a component's commercial or enterprise licence | ✅ | [#234](https://github.com/queve-ai/queve-nano/issues/234) |
| NFR-03 | **Any infrastructure.** Deployed with Docker Compose on any Linux host, without Kubernetes; domain, certificates, identity provider and storage are configuration. Nodes need outbound connectivity only | 🟡 | [#30](https://github.com/queve-ai/queve-nano/issues/30) · [#85](https://github.com/queve-ai/queve-nano/issues/85) · [#233](https://github.com/queve-ai/queve-nano/issues/233) |
| NFR-04 | **Hardware-agnostic.** No assumption about a GPU model or vendor; the whole platform can run CPU-only for development and tests | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) · [#57](https://github.com/queve-ai/queve-nano/issues/57) |
| NFR-05 | **Python** for all own code; **server-rendered HTML** for the own pages, with minimal JavaScript | ✅ | [#13](https://github.com/queve-ai/queve-nano/issues/13) · [#73](https://github.com/queve-ai/queve-nano/issues/73) |
| NFR-06 | **Container images** for the own code, published to Docker Hub for `linux/amd64` and `linux/arm64` | ✅ | [#11](https://github.com/queve-ai/queve-nano/issues/11) |
| NFR-07 | **English only** in the repository: code, documentation, commit messages and issues. The only exception is the translations of the user interface. No reference to any specific organization or deployment | ✅ | [#1](https://github.com/queve-ai/queve-nano/issues/1) · [#9](https://github.com/queve-ai/queve-nano/issues/9) |
| NFR-08 | **Privacy:** no prompt or response content is stored by the platform outside the chat history and the deferred results, which expire; logs and usage records carry no content | ✅ | [#25](https://github.com/queve-ai/queve-nano/issues/25) · [#56](https://github.com/queve-ai/queve-nano/issues/56) |
| NFR-09 | **Pinned versions** of every component, upgraded through a reviewed change with the integration tests passing against the new version | ✅ | [#9](https://github.com/queve-ai/queve-nano/issues/9) · [#192](https://github.com/queve-ai/queve-nano/issues/192) |
| NFR-10 | **Tests:** unit tests; integration tests against real LiteLLM and Keycloak in containers and against fake OpenAI-compatible servers; end-to-end tests of the web pages; a GPU test suite, marked and run manually on a GPU machine. Every bug fix starts with a failing test | ✅ | [#9](https://github.com/queve-ai/queve-nano/issues/9) · [#99](https://github.com/queve-ai/queve-nano/issues/99) |
| NFR-11 | **Visual style:** the own pages use the project's stylesheet and logo (copied once from the design they are based on, maintained here) | ✅ | [#73](https://github.com/queve-ai/queve-nano/issues/73) |
| NFR-12 | **Secrets** never live in the repository; every secret is configuration | ✅ | [#13](https://github.com/queve-ai/queve-nano/issues/13) |
| NFR-13 | **Deployable with one script.** Every release has a script that installs, upgrades and operates the platform with only Docker, without the repository. The configuration is chosen at the first start and persists on the machine: later starts and upgrades keep it | ✅ | [#81](https://github.com/queve-ai/queve-nano/issues/81) · [#85](https://github.com/queve-ai/queve-nano/issues/85) |
| NFR-14 | **Languages:** the own pages are in English and Spanish, in the language of the browser unless the person chooses another. A new language is only one more file | ✅ | [#73](https://github.com/queve-ai/queve-nano/issues/73) |

## 6. Out of scope

queve-nano deliberately does **not** provide the following, because each would need substantial own code:

- splitting long recordings, texts or documents and joining the results: it belongs to the application that uses the API, which knows how it wants them;
- an admission queue with a bounded wait and a "service busy" answer (requests are rejected with 429 when a deployment is full);
- fair ordering of deferred work between projects (deferred work runs in arrival order);
- a single quota with reservation for interactive and deferred work;
- project priorities and reserved time slots (for example, for exams);
- delegated tokens so that services spend from a person's quota;
- a separate chat history per project;
- isolation of lent machines from the platform when the platform controls their Docker (NOD-08 is the alternative);
- calibration of each model on each node against a service-level objective;
- automatic notification of alias changes to the affected people (announced outside the platform).
