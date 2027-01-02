# Code overview

queve-nano configures existing components before writing code. The goal is **as little own code as possible**, because somebody has to maintain it. This page says what own code there
is, where it is, what it costs, and why it had to be written.

## By edition

The [editions](../product/administrators/editions.md) are also directories in the code. Each one adds its own code to the one below, and none needs the ones above it. So whoever
installs, adapts or makes a fork of a smaller edition **has less code to maintain**:

<div class="editions" markdown="1">

💬 **[AI services edition](#the-ai-services-edition)**
Some 148 lines more, in `editions/ai-services`

📊 **[Web admin edition](#the-web-admin-edition)**
Some 4,100 lines more, in `editions/web-admin`

🔌 **[Models API edition](#the-models-api-edition)**
Some 5,000 lines, in `editions/models-api`

</div>

Besides, [the installer](#the-installer-for-all-of-them) has some 1,000 lines, and is the same one for all of them.

AI services is the edition with the most features for users, and the one with the least code: the chat is LibreChat, and only has to be joined to the rest.

## How it is organised

| Where | What it has |
|---|---|
| [`editions/models-api`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api) | The gateway, its databases and the entry. Inside, one directory for each module: `batches`, `nodes`, `monitoring` and `engines` |
| [`editions/web-admin`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin) | The sign-in and the pages of the projects |
| [`editions/ai-services`](https://github.com/queve-ai/queve-nano/tree/main/editions/ai-services) | One directory for each service for users. Today, `chat` |
| [`install`](https://github.com/queve-ai/queve-nano/tree/main/install), [`queve-nano`](https://github.com/queve-ai/queve-nano/blob/main/queve-nano), [`install.sh`](https://github.com/queve-ai/queve-nano/blob/main/install.sh) | The installer, and the script that operates the platform |
| [`scripts`](https://github.com/queve-ai/queve-nano/tree/main/scripts), [`tests`](https://github.com/queve-ai/queve-nano/tree/main/tests) | What checks and publishes the repository |

Inside an edition there are modules. Each one, and the edition itself, has the same parts:

- `compose.yaml`: its services, that are containers of [existing components](../product/administrators/services.md), with their configuration next to it.
- `module.json`: its options, its secrets and its databases, for the installer.
- `python`: its own code, if it has any, in its own package. No package imports another, except the base, `nano`.

## How to read the numbers

Each edition has a table with what each feature costs, and what you lose without it. Below the table is why each one has own code, and **when it can be removed**, for example with a new
version of a component.

They are lines without comments or empty lines. It is an overview, and not an exact account: some features use the code of others, and a test often checks several. The Compose files, the
configuration of the components and the workflows of GitHub are not counted. Which files are in each row is in [`own-code.json`](https://github.com/queve-ai/queve-nano/blob/main/docs/development/own-code.json), and `scripts/check_own_code.py` fails if a directory
has no reason here, or if a number is old.

## The Models API edition

| Feature | Code | Tests | Without it |
|---|---|---|---|
| The base: database, options and start | 269 | 71 | You have the chat, the gateway and the sign-in, configured by hand, and nothing of what follows |
| The credit of a key | 159 | 73 | Whoever only has a key does not know how much is left, until a request is rejected |
| Whose the spend is | 76 | 72 | Each person has a limit for each thing that they use, and can spend the sum |
| What each model is for | 331 | 145 | Users and applications only see the names of the models, and have to ask what each one can do and costs |
| The change of the gateway | 38 | 100 | Some requests are lost in each upgrade, more if there are many users |
| The models of another platform | 351 | 157 | An administrator looks for the address, the type and the prices of each model, and writes them by hand. And again when they change |
| The start page | 144 | 10 | Whoever only has a key opens the address and finds an error, without knowing if it is the right one or whom to ask |
| Flexible and batch prices | 213 | 206 | Who can wait pays the same, and does not leave its place to the others |
| Batches | 1147 | 516 | There is no `/v1/batches`. Each person writes a program that sends their requests, and that goes on after a failure |
| Batches of images, audio and video | 93 | 373 | People can only ask for text. An image needs its own program, with its own queue and its own files |
| Nodes with the engine of their owner | 1115 | 603 | You configure the tunnel of each machine, and add and withdraw its models, by hand. Nobody tells you when its last answer has ended |
| Nodes managed from the platform | 597 | 760 | The owner of each machine starts and changes its engine |
| Recipes that others publish | 322 | 248 | You look for the options that work on each GPU, and copy a long command for each model |
| The owner takes their machine back | 73 | 0 | The owner asks an administrator, or stops the containers and cuts the answers |
| Projects of each node | 38 | 0 | Everybody uses every machine, or each model has another name on the machines that are only for some |
| Metrics of the nodes and the batches | 48 | 0 | You write each node, with the key of its engine, in Prometheus, and do not see how much work waits |
| Dashboards | 0 | 49 | You ask Prometheus for each number. Without own code: Grafana, its configuration and a file |
| Alerts | 0 | 39 | You know that something has failed when people complain. Without own code: Grafana, two small services and a file |
| **Total** | **5014** | **3422** | |

The batches and the nodes are almost all of it. The gateway, the budgets, the engines, the dashboards and the alerts have almost none, because they are only configured. The metrics are
also tested with the nodes.

### The base

Where: [`editions/models-api/python/nano`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/python/nano).

- **What it does.** The schema, the options, the encryption of the keys, the client of LiteLLM and HTTP, for all the rest.
- **What exists.** Libraries, and it only joins them: psycopg, cryptography and Starlette. A tool of
  migrations or an ORM would be more to configure than the few tables that there are.
- **Remove it when** no other feature has own code.

Two scripts prepare the components at the start:

| Piece | What it does | Why not an existing component |
|---|---|---|
| [`editions/models-api/database`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/database) | A user and a database for each component | The image of **PostgreSQL** creates only one, and only the first time |
| [`editions/models-api/llama-cpp`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/llama-cpp) | Downloads the model of the trial and checks its SHA-256 | **llama.cpp** downloads models, but does not check that they are the expected ones |

### The credit of a key

Where: [`editions/models-api/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm).

- **What it does.** `GET /api/queve/v1/key`, which says how much is left to a key, in the format of OpenRouter. It takes the limit
  that is going to be exhausted first, of the key, the person or the project. It also says what is spent now, and writes
  whose limit has ended in the error of a request.
- **What exists.** **LiteLLM** answers `/key/info`, but it does not say what is left in the project. `/team/info` says it,
  and also shows the keys and the spend of the others. OpenAI has nothing for a key without administration rights.
  What LiteLLM stores lacks the last minute, and it rejects requests with another counter. Its error has the internal
  name of the limit.
- **Remove it when** LiteLLM says what is left to a key.

### What each model is for

Where: [`editions/models-api/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm).

- **What it does.** `GET /api/queve/v1/models`, with what each model of a key can do and costs, also of the aliases.
- **What exists.** **LiteLLM** stores it, and `/model_group/info` shows it, but it turns what nobody has declared into a *no*, does not say the exact model of an alias, and counts the machines that
  the project cannot use. It also sends a request to a model of another type, and then sets the machine apart for everybody because its engine answers 404: here it is rejected before.
- **Remove it when** LiteLLM says what is not known, and checks the type.

### The change of the gateway

Where: [`editions/models-api/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm).

- **What it does.** When the gateway is replaced, the one that leaves stops taking connections, and answers all the ones that had arrived.
- **What exists.** **Uvicorn**, the web server of LiteLLM, ends the answers in progress, but closes the connections that it had not read yet. With several processes, the main one goes on taking
  connections that nobody answers. **Caddy** can ask again, but it does not know if a question that costs had started.
- **Remove it when** Uvicorn answers what has arrived before it leaves.

### The models of another platform

Where: [`editions/models-api/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm).

- **What it does.** `./queve-nano connect` adds the models that a key can use in another queve-nano, and updates them. In the gateway, it keeps them away from the projects with sensitive data, and says to the user that a fault of that key is not theirs.
- **What exists.** **LiteLLM** keeps the key, encrypted, and sends the requests. It does not read the models of another gateway with their types and prices, and passes on its errors as if they were of the user.
- **Remove it when** LiteLLM copies the models of another LiteLLM.

### The start page

Where: [`editions/models-api/caddy`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/caddy).

- **What it does.** It is one file that Caddy serves in `/start`, in all the editions, and that is the first page of *Models API*. It says what the edition has and where to go, and shows in the browser, with the API,
  what can be done with a key.
- **Why not a component.** The page of the models of LiteLLM has its administration next to it, and does not know about the chat or the projects. The rest of the
  editions already have a first page, but a user of a program does not enter them.

### Flexible and batch prices

Where: [`editions/models-api/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm).

- **What it does.** The price and the priority of the flexible and batch classes. For images and speech it also
  writes the cost in the answer, because LiteLLM ignores there the price of the request.
  In speech it passes the options of the engine, such as the lyrics of a song, that LiteLLM drops, and counts the
  seconds of the music.
- **What exists.** **LiteLLM** has a price for `flex`, but it has to be written in each model, and none for
  `batch`. It does not turn the class into a priority of the engine, and lets anybody send their own priority.
- **Remove it when** LiteLLM has a factor for each class, and gives the engine its priority.

### Batches

Where: [`editions/models-api/batches/python/nano_batches`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/batches/python/nano_batches), [`editions/models-api/python/nano`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/python/nano).

- **What it does.** The batch API: files, batches, and the worker that sends the requests.
- **What exists.** **LiteLLM** has `/v1/batches`, but only forwards it to a provider that runs batches, and to
  store and own the files it uses a module that is not open source. **vLLM** runs a file of requests, but as a
  program that takes the whole engine, without budgets or keys. **Celery** distributes tasks, but the API, the
  files, the budgets and the state of a batch would still be own code, plus one more service.
- **Remove it when** LiteLLM, or the engines, run batches on the same engine as the chat, with its budgets.

Holding them at peak hours and while the engine has a queue is about 100 of those lines. The priorities of vLLM and
SGLang already make a batch give way, but llama.cpp has none, and no engine knows the hours.

The worker also has the clock of the checks of people and nodes.

### Batches of images, audio and video

Where: [`editions/models-api/batches/python/nano_batches`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/batches/python/nano_batches).

- **What it does.** It takes the images and the audio out of the answers of the engines, and stores them as files. For what needs a
  file, it turns the line into a form. The rest is in the code of the batches,
  such as waiting for a video: some 60 lines that ask the engine for its state, also after a restart.
- **What exists.** **LiteLLM** reaches the engines and charges for what they make, but does not keep it, nor waits for a video. The batches of
  **OpenAI** leave the images inside the file with the results, which is then too large, and do not have speech.
- **Remove it when** the batches above are removed.

### Nodes with the engine of their owner

Where: [`editions/models-api/nodes/python/nano_nodes`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/python/nano_nodes).

- **What it does.** The list of the nodes, their passwords, which of their models are approved, and pausing them
  without cutting any answer.
- **What exists.** **Chisel** has the tunnel, but not a list of machines. **LiteLLM** shares the requests and can
  pause a model, but does not know if the machine is there, nor when its answers have ended. The complete
  products, such as GPUStack, were discarded: see [the study](nodes-study.md).
- **Remove it when** all the engines are in the network of the platform, or LiteLLM accepts engines that
  connect to it.

### Nodes managed from the platform

Where: [`editions/models-api/nodes/python/nano_nodes`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/python/nano_nodes), [`editions/models-api/nodes/sockguard`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/sockguard).

- **What it does.** It turns the recipe of an engine into what Komodo starts on the machine, with the tunnel,
  and replaces its agent in the upgrades. The rules say what the platform can do with the Docker of a node.
- **What exists.** **Komodo** starts any container and has a page for it, but does not know about models, the
  gateway, or waiting for the answers in progress. The rules are the preset of **Sockguard** for Komodo,
  stricter.
- **Remove it when** you do not manage machines of others, or they join a cluster, as with Kubernetes.

### Recipes that others publish

Where: [`editions/models-api/nodes/python/nano_nodes`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/python/nano_nodes).

- **What it does.** It reads a recipe of the format `queve-recipe/1`, rejects what is not fixed or not known, and compares its GPU with the one of the machine.
- **What exists.** The tools that start models from a catalogue, such as **Ollama**, bring their own engine and their own list. None starts vLLM or SGLang with the options that others have tested on a GPU.
- **Remove it when** you only use models whose command you write.

### The owner takes their machine back

Where: [`editions/models-api/nodes/python/nano_nodes`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/python/nano_nodes).

- **What it does.** The two addresses that the script of an owner calls: one waits for the answers and stops the
  engine, and the other one starts it again.
- **What exists.** **Komodo** can stop an engine, but only somebody with an account in it, and without waiting for
  the answers. Stopping the containers by hand frees the GPU, and cuts them. **Slurm** gives a machine to whoever
  asks, but its owner would have to send their programs to it.
- **Remove it when** owners do not need their machines, or cut answers do not matter.

### Projects of each node

Where: [`editions/models-api/nodes/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/litellm).

- **What it does.** For each request, it removes the machines that its project cannot use. The choice of the
  administrator is in the code of the nodes.
- **What exists.** **LiteLLM** gives each project its list of models, but not of machines: the model of those
  nodes would need another name, which each person has to know. Its routing by tags also listens to the tags of the
  request, that anybody can write.
- **Remove it when** LiteLLM can limit a machine of a model to some teams.

### Whose the spend is

Where: [`editions/models-api/litellm/payer.py`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/litellm/payer.py).

- **What it does.** It tells LiteLLM of which person each request is, only from its key: so each person has one limit in each project, whatever they use, and nobody spends in the name of another one.
- **What exists.** **LiteLLM** has budgets for *end users*, and this uses them. But it believes who calls about who that is. Its limit of the members of a team only counts their own keys, and
  with thousands of members its teams take seconds.
- **Remove it when** LiteLLM can take the end user from the key.

### Metrics of the nodes and the batches

Where: [`editions/models-api/nodes/python/nano_nodes`](https://github.com/queve-ai/queve-nano/tree/main/editions/models-api/nodes/python/nano_nodes).

- **What it does.** It tells Prometheus which nodes there are, gives it the metrics of their engines through
  the tunnel, and says which nodes are ready and how many requests of batches wait.
- **What exists.** **Prometheus** can ask for a list of targets, but somebody has to give it, and it uses only
  one key for all of them. **Komodo** measures the machines, but not the engines, and only of the managed nodes.
- **Remove it when** the nodes are removed.

## The Web admin edition

| Feature | Code | Tests | Without it |
|---|---|---|---|
| The sign-in, joined to the platform | 7 | 0 | The chat cannot reach the sign-in, because it only accepts HTTPS. The rest of the sign-in is the configuration of Keycloak |
| Personal quota, and blocking who leaves | 229 | 26 | You create the budget of each person by hand. Whoever is disabled in Keycloak goes on using their keys |
| Page of projects and keys | 1172 | 574 | An administrator creates and delivers each key. The interface of LiteLLM only lets in 5 people with single sign-on without a licence |
| The design of that page | 908 | 0 | It works the same, without the look of queve |
| Owners who manage their project | 1000 | 342 | An administrator adds and removes everybody, and changes their limits |
| Applications that spend for people | 817 | 661 | Each user creates a key and pastes it in the application, or the application has one for everybody and nobody knows who spends |
| **Total** | **4133** | **1603** | |

The design is the largest file of the project. The personal quota is also tested with the projects.

### The sign-in, joined to the platform

Where: [`editions/web-admin/tls`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin/tls).

- **What it does.** The internal certificate of Keycloak.
- **What exists.** **Caddy** has certificates for the entry, but LibreChat calls Keycloak inside the network, and only accepts HTTPS.
- **Remove it when** LibreChat accepts a sign-in without HTTPS inside the network.

### Personal quota, and blocking who leaves

Where: [`editions/web-admin/python/nano_web`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin/python/nano_web).

- **What it does.** The personal project of each person, and blocking the keys of whoever is disabled or
  deleted in Keycloak.
- **What exists.** **LiteLLM** can give a budget to each end user, but it only works for the chat, and not for
  their keys. Neither does it know who arrives or is disabled, because its keys do not depend on the sign-in.
  **Keycloak** does not tell it to anybody.
- **Remove it when** LiteLLM receives the changes of people from Keycloak, without a commercial licence.

### Page of projects and keys, and its design

Where: [`editions/web-admin/python/nano_web`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin/python/nano_web).

- **What it does.** Each person sees their projects, and creates and revokes their keys, in their language. The owners
  also manage the keys of the project, for the programs that work by themselves.
- **What exists.** The interface of **LiteLLM**, whose single sign-on only lets in 5 people without a commercial
  licence. See [the console of the projects](#the-console-of-the-projects). The sign-in is a redirection
  and one request to Keycloak: **Authlib** or **oauth2-proxy** would be one more component to update for that.
  The languages are of gettext, with **Babel**.
- **The design** is one file of styles, the largest of the project. It is the design of queve, and changes
  nothing of what the page does. A library of styles would be fewer lines, with another look.
- **Remove it when** LiteLLM opens its single sign-on.

### Owners who manage their project

Where: [`editions/web-admin/python/nano_web`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin/python/nano_web).

- **What it does.** The commands and the page that manage the people of a project: their roles, their limits and the invitations. Who they are is in a table of `nano`.
- **What exists.** **LiteLLM** needs a commercial licence for administrators of a team, has no more roles than that one, and only invites
  people to itself. It reads the members of a team as a whole: with 50,000 it takes 28 seconds. In **Keycloak**, an owner would have to see everybody, and could not add whoever has never
  signed in.
- **Remove it when** LiteLLM has roles in its teams without a licence, and teams of thousands of people.
- `moving.py` is only for the upgrade from the versions before 0.13.

### Applications that spend for people

Where: [`editions/web-admin/python/nano_web`](https://github.com/queve-ai/queve-nano/tree/main/editions/web-admin/python/nano_web).

- **What it does.** The command that registers an application, and the addresses where it asks for the projects of who has signed in, and for a key of that person.
- **What exists.** **Keycloak** checks the application and the token of the person, and there is no code for that. **LiteLLM** creates the key and applies the budgets, but its sign-in
  with tokens needs a commercial licence, and one key for the whole application does not apply the limits of each person.
- **Remove it when** LiteLLM accepts the tokens of Keycloak without a commercial licence, with the teams of each person.

### The console of the projects

People create their keys, and owners manage the people of their projects, on pages of `nano`. These are the
two decisions behind them, with what was gained and lost, so that they can be reviewed. The
facts were checked with LiteLLM 1.115.0 and Keycloak 26.8.4, in December 2026.

#### Why our own console

| Option | For | Against |
|---|---|---|
| **Our own page** (chosen) | One place for keys, people, spend and the personal quota. Each person only sees what is theirs. Our design and languages | It is own code to maintain. `nano` has to check who is an owner |
| The interface of LiteLLM | No code. It already has keys, teams and spend | Its single sign-on is limited to 5 people without a commercial licence, which is paid, yearly and negotiated for each installation. So is naming the administrators of a team |
| The console of Keycloak, for the members | No code. An owner can be limited to their group | An owner sees the name and email of the whole organization. Only people who have already signed in can be added. It has neither keys nor spend, and it is made for administrators |

LiteLLM does everything that it can also with our own page: it filters the keys of each person,
applies the budgets and limits, and records the spend.

**Review it if** LiteLLM offers single sign-on and administrators of teams without those limits,
or if an installation has its licence.

#### Why the projects are in LiteLLM, and Keycloak is only the sign-in

| | LiteLLM is the source (chosen) | Keycloak is the source |
|---|---|---|
| A change of people or budget | Immediate, there is only one copy of each thing: the people in `nano`, and the budget in LiteLLM | It has to be copied: up to 5 minutes if it is made in Keycloak |
| Own code | Less: who is in each project, and who was disabled | A synchronization that creates, corrects and removes teams and members |
| Speed | Reading a project takes 0.03 s | Almost 6 s for some 20 projects without changes, asking Keycloak for the members of each one |
| Permissions of `nano` in Keycloak | Only to read people | To change the members of any project |
| Administrators | Projects and budgets in LiteLLM, and people with a command | Members in Keycloak, and spend in LiteLLM |
| Projects in other services | They have to ask LiteLLM | Any service with the sign-in receives the groups of a person |
| Projects from the groups of the organization | Own code | Keycloak can map the groups of the external provider |
| Who changed the members | The log of `nano` | Also the events of Keycloak, but with the account of `nano` for what is done on the page |
| Changing LiteLLM for another gateway | The projects have to be moved, and also the keys and the spend | Only the keys and the spend |

It was first made with Keycloak as the source (#66), because owners were going to manage their
members in its console. With our own page, that reason disappeared, and it was changed (#67)
before any release. In 0.12 the people of the shared projects left LiteLLM, that could not
have thousands in a team (#283).

**Review it if** another service needs to know the projects of each person, if they have to
come from the groups of the organization, or if LiteLLM is replaced.

## The AI services edition

| Feature | Code | Tests | Without it |
|---|---|---|---|
| The chat, joined to the gateway | 119 | 208 | The chat does not have its list of models ready, stops recognising people if the address changes, and breaks the sign-in of who starts there |
| The AI services, joined to the platform | 29 | 0 | There is no database for them, nor the models of formulas |
| **Total** | **148** | **208** | |

### The chat, joined to the gateway

Where: [`editions/ai-services/chat/litellm`](https://github.com/queve-ai/queve-nano/tree/main/editions/ai-services/chat/litellm), [`editions/ai-services/chat/librechat`](https://github.com/queve-ai/queve-nano/tree/main/editions/ai-services/chat/librechat).

- **What it does.** The key with which the chat lists the models, and the first alias. After a change of the
  address of the platform, it lets people enter in the chat again. And what the chat installs in the browser leaves alone the other
  pages: it is the file of LibreChat, with two more lines.
- **What exists.** **LiteLLM** only creates keys through its API, and an alias of its configuration file cannot
  be changed later in its interface. **LibreChat** rejects whoever was identified by another address, and has
  no option for it.
- **Remove it when** LiteLLM accepts keys in its configuration, and LibreChat a change of address and other pages in the same one.

### The AI services, joined to the platform

Where: [`editions/ai-services/services`](https://github.com/queve-ai/queve-nano/tree/main/editions/ai-services/services).

- `create-database.sh` creates the database of the services, and the user of their chat, in the one that the platform already has.
- `download.py` downloads the models that read formulas, with their sums, once.

The code of the services themselves is in [`ai-services/`](ai-services/README.md), and it is not counted here: it is a product that is also used without this platform. It has its own page, with its parts and its tests.

## The installer, for all of them

| Feature | Code | Tests | Without it |
|---|---|---|---|
| Installation, copies and upgrades | 833 | 1237 | You write the options and some 25 secrets in `.env`, and copy and restore each database yourself |
| Check of a computer that is lent | 139 | 94 | Its owner finds what is missing one failure at a time, with the administrator waiting |
| **Total** | **972** | **1331** | |

### Installation, copies and upgrades

Where: [`install.sh`](https://github.com/queve-ai/queve-nano/blob/main/install.sh), [`queve-nano`](https://github.com/queve-ai/queve-nano/blob/main/queve-nano), [`install/python/nano_install`](https://github.com/queve-ai/queve-nano/tree/main/install/python/nano_install).

- **What it does.** It asks for the options and checks them, generates the secrets, and copies, restores and
  upgrades the platform with one command.
- **What exists.** **Docker Compose** does all the work, and reads a `.env` file. But it neither generates
  secrets, nor checks the values, nor asks the identity provider for its addresses, nor copies the databases
  before an upgrade.
- **Remove it when** the installation is done with another tool that has those steps, such as a chart of Helm.

### Check of a computer that is lent

Where: [`check-gpu.sh`](https://github.com/queve-ai/queve-nano/blob/main/check-gpu.sh).

- **What it does.** Whoever is going to lend a GPU runs it before anything else. It says if Docker, the driver, the GPU inside a container, the disk and the connection to the platform are right, and how to get what is missing.
- **What exists.** **`nvidia-smi`** and **`docker info`** say it, for who knows how to read them. It only runs them, one after the other, and explains what they answer.
- **Remove it when** the agent of the managed nodes checks it before it joins.

## What is only in the repository

None of this is in what people install.

| What | Code | Tests | Without it |
|---|---|---|---|
| The components that are only configured | 0 | 867 | Nobody notices that a new version of LiteLLM, Keycloak or an engine breaks the budgets, the sign-in or the privacy |
| The environment of the tests | 0 | 349 | There are no integration tests |
| Rules of the repository | 281 | 248 | Somebody checks by hand each change: private data, language, documentation, specification and this page |
| Publishing a version | 45 | 0 | Whoever installs it has to download the repository, and not one file |
| **Total** | **326** | **1464** | |

They are in [`scripts`](https://github.com/queve-ai/queve-nano/tree/main/scripts), and why each one is there:

| Piece | What it does | Why not an existing component |
|---|---|---|
| `embed_configs.py` | The Compose file that each person has, in one piece | **Docker Compose** can use a file from a registry, but nobody can read or adjust it, it needs a very recent version, and it ignores the local configurations without any error |
| `complete_release.sh` | The script and the links in each GitHub release | **release-please** only writes the changes |
| `docs.sh` | It shows the documentation while it is written | **Zensical** does everything: it is only its command, with its version and only in this machine |
| `check_content.py` | Looks for the terms of a private list | **gitleaks** can look for them, but shows what it finds, and its rules would be in the repository |
| `check_english.py`, `check_own_code.py` | Rules of this project: language, and this page | There is no tool for rules that are only ours |
| `check_openspec_change.py`, `classify_changes.py`, `check_pr_title.py` | A change of code brings its specification, documentation skips the slow tests, and the title follows the convention | **OpenSpec** validates the files, but not that they are there. The GitHub Actions of other authors for the rest would need more permissions than a few lines of Python |
