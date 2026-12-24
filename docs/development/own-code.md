# Own code, and why

queve-nano configures existing components before writing code. This page answers, for each
piece of own code, **why an existing component is not used directly**. Every file of
`src/nano`, `config` and `scripts` with code has to be here: `scripts/check_own_code.py`
fails otherwise. Remove the piece when its reason disappears, for example with a new version
of the component.

## In the platform

| Piece | What it does | Why not an existing component |
|---|---|---|
| `src/nano/batches.py`, `src/nano/batch_file.py`, `src/nano/worker.py` | The batch API: files, batches and the worker that sends the requests | **LiteLLM** has `/v1/batches`, but only forwards it to a provider that runs batches. To store and own the files it uses a module that is not open source. **vLLM** runs a file of requests, but as a program that takes the whole engine, without budgets or keys. **Celery** distributes tasks, but does not have the API, the files, the budgets or the state of a batch: they would still be own code, plus one more service |
| `src/nano/database.py`, `src/nano/settings.py`, `src/nano/crypto.py`, `src/nano/web.py` | What the batch API needs: schema, options, encryption of the keys and HTTP | They only join libraries (psycopg, cryptography, Starlette). A migration tool or an ORM would be more code to configure than the three tables that there are |
| `src/nano/identity.py`, `src/nano/projects.py` | Creates projects, and carries the projects and members of Keycloak to LiteLLM | **LiteLLM** creates teams from the groups of a single sign-on, but only when a person signs in to its interface, which is limited to 5 people without a commercial licence. It neither notices who leaves or is disabled until then, nor receives changes from **Keycloak**, which does not send them |
| `src/nano/init.py`, `src/nano/__main__.py`, `src/nano/__init__.py` | `nano init`: the first configuration and its secrets | **Docker Compose** reads a `.env` file, but neither generates secrets nor asks the identity provider for its addresses |
| `config/litellm/service_classes.py` | The price and the priority of the flexible and batch classes | **LiteLLM** has a price for `flex`, but it has to be written in each model, and none for `batch`. It does not turn the class into a priority of the engine, and lets anybody send their own priority |
| `config/litellm/create-chat-key.py` | The key of the chat, the personal budget and the first alias | **LiteLLM** only creates keys and budgets through its API, and an alias in its configuration file cannot be changed later in its interface |

## Scripts at the start

| Piece | What it does | Why not an existing component |
|---|---|---|
| `config/postgres/create-databases.sh`, `config/nano/create-database.sh` | A user and a database for each component | The image of **PostgreSQL** creates only one, and only the first time |
| `config/tls/create-certificate.sh` | The internal certificate of Keycloak | **Caddy** has certificates for the entry point, but LibreChat calls Keycloak inside the network, and only accepts HTTPS |
| `config/llama-cpp/download-model.sh` | Downloads the model of the trial and checks its SHA-256 | **llama.cpp** downloads models, but does not check that they are the expected ones |

## In the repository

| Piece | What it does | Why not an existing component |
|---|---|---|
| `scripts/embed_configs.py`, `scripts/publish_compose.sh` | The Compose file that is published | **Docker Compose** publishes a file with local configurations without any error, but then it does not start on another machine |
| `scripts/check_content.py` | Looks for the terms of a private list | **gitleaks** can look for them, but shows what it finds, and its rules would be in the repository |
| `scripts/check_english.py`, `scripts/check_docs.py`, `scripts/check_own_code.py` | Rules of this project: language, documentation of the release and this page | There is no tool for rules that are only ours |
| `scripts/check_openspec_change.py`, `scripts/classify_changes.py`, `scripts/check_pr_title.py` | A change of code brings its specification, documentation skips the slow tests, and the title follows the convention | **OpenSpec** validates the files, but not that they are there. The GitHub Actions of other authors for the rest would need more permissions than a few lines of Python |
