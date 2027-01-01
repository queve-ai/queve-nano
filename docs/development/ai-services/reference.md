# Reference of the SDK

What a service can use, by topic. To learn it in order, start with the [tutorial](tutorial/README.md). The SDK is the Python package
`queve_service`, in `packages/queve-service-sdk/`. The description of each function is in its module.

## What a service can import

Only the SDK (`queve_service`), the common package (`queve_common`), Django, and what is in its own `requirements.txt`. Not another service,
nor the adapter. So the same service works alone, in its tests and on any platform.

| It needs | It uses |
|---|---|
| Who calls, and what they may do | [The context](#the-context) of the request |
| A model | [`ctx.models`](#the-models) |
| A long task | [Jobs](#jobs) |
| To know that something has happened | [Events](#events) |
| Something of another service | [Its API](#the-api-between-services) |
| To keep files, or sealed data | [Files and data](#files-and-data) |
| A setting or a secret | [`service.setting`](#settings-and-features) |

If a platform may lack what you need, ask for the [capability](README.md#what-this-platform-has), never for the platform:

```python
if service.platform.has("jobs@1"):
    ...
service.platform.require("jobs@1")   # or 501 capability_absent
```

## The files of a service

| File | What it is |
|---|---|
| `queve-service.toml` | [The manifest](#the-manifest) |
| `service.py` | The `Service`, its routes, its calls from the platform and its types of job |
| `urls.py`, `internal.py` | The addresses of its API, and those of the calls from the platform |
| `apps.py` | Imports `service.py` when the process starts |
| `models.py`, `migrations/` | Its data |
| `openapi.yaml` | The description of its API |
| `locale/es.json` | [Its texts](#texts) in Spanish |
| `conf.py` | Optional: settings of Django, the names in upper case |
| `requirements.txt`, `tests/requirements.txt` | Optional: what it needs, and what only its tests need |
| `frontend/` | [Its page](#pages) |
| `executor/` | Optional: [its steps](#steps-that-are-not-of-a-model) that are not of a model |
| `tests/` | [Its tests](#tests) |

## The manifest

`queve-service.toml` says what the service is. The platform reads it without importing the service. It starts with `manifest = 1` and
`contract`, the version of the contract that it needs; the SDK speaks the 1.2. `config/api/queve-manifest-v1.schema.json` has all the
fields.

**Not everything has an effect on this platform.** The contract also serves a platform with prices or with its own pages of management.

| Table or field | Here | What it is |
|---|---|---|
| `[[service]]` | ✅ | The service, in the list of the project |
| `[[page]]` | ✅ | [A page](#pages) inside the frame |
| `[[job_type]]` | ✅ | [A type of job](#jobs) |
| `[[consumer]]`, `[[event]]` | ✅ | [Events](#events) that it receives and that it sends |
| `[[periodic]]`, `[[check]]` | ✅ | [Tasks and checks](#tasks-and-checks) |
| `[[setting]]`, `[[feature]]` | ✅ | [Settings and features](#settings-and-features) |
| `hooks = ["remaining"]` | ✅ | What is left of a project, when it is deleted |
| `capabilities` | ✅ | Optional parts of the contract that it uses |
| `database_extensions` | ✅ | It needs PostgreSQL with that extension. Without `SERVICE_DATABASE_URL`, the process does not start |
| `middleware` | ✅ | Middleware of Django, for its own pages |
| `[[route]]` | ❓ | Only `max_body_mb`: how large the files of a request can be. The container serves every address of `urls.py` |
| `[[price]]`, `[[job_type.cost]]` | ❌ | Prices. Only `limits`, of the types that are immediate, is checked |
| `contributions`, `[deferred]`, `platform_key`, `[[served_models]]` | ❌ | Nothing asks for them |

What has no effect does no harm, and the double of the tests does use some of it, such as the prices.

### `[[service]]`

| Field | What it is |
|---|---|
| `id`, `name`, `note` | Its identifier, its name and a sentence about it |
| `group`, `order` | Its group and its place in a catalogue. The schema asks for them; this platform does not use them |
| `web`, `api` | Whether it has a page, and whether programs can use it |
| `uses` | What it asks for: a use of the models (`chat`, `reasoning`, `agent`, `embedding`, `rerank`, `stt`, `tts`, `image`), `models` to list them, a model by its name (`model:video-*`), the jobs of a type (`jobs:transcription`) or another service (`service:agentplugins`) |
| `optional_uses` | Those of `uses` without which it still does something |
| `model_needs` | What it needs of the model of a use, if the user can [choose it](#let-the-user-choose) |
| `feature` | The [feature](#settings-and-features) that turns it on |

A service without a model for one of its `uses` is not offered, unless it is in `optional_uses`. If there is one but the chosen project does
not allow it, the list says so.

### `[[page]]`

| Field | What it is |
|---|---|
| `path` | Its address in the project, with its parameters: `"notes/"`, `"notes/{note}/"`. Each parameter is an attribute of the element |
| `element` | The name of its element of HTML, with a `-` |
| `script` | The module that defines the element, such as `"notes/page.js"` |
| `title`, `name` | Its title, and a name for it |
| `attributes` | Fixed attributes of the element: `{ kind = "images" }` |
| `service` | Which `[[service]]` it is of, if there are several |
| `feature` | The feature that turns it on |
| `frame = "bar"` | The whole window, with a small bar above |

A page with `scope = "admin"` is not shown here: the container has no pages of administration.

### `[[job_type]]`

| Field | What it is |
|---|---|
| `name`, `service` | The type, and the `id` of its `[[service]]` |
| `pattern` | `single`, `map-merge` and `split-map-merge`, whose parts end in `on_merge`; `hooks`, in which only your code says what comes next; and `immediate`, for what is already done |
| `hooks` | `true` if the service registers a class for it |
| `label`, `noun`, `result_labels` | Its name, the name of several ones, and the name of each result |
| `id_prefix` | The start of the identifiers of its jobs; `job_` by default |
| `fatal_part_failure` | Whether a part that fails makes the job fail. Yes by default |
| `in_jobs_api` | Whether a program can order it and see it in `/api/queve/v1/jobs`. Yes by default |
| `max_active`, `max_per_project_day` | How many a user can have without ending, and a project in a day: a number, or the name of a `[[setting]]` |
| `silent` | Whether the service itself says how it goes, in its page |

## The service and its routes

```python
from queve_common.texts import texts_of
from queve_service import ACT, MEMBER, QueveError, Service
from queve_service.http import check_keys, json_body, ok, require_open

service = Service("notes")
t = texts_of(__file__)


@service.route(GET=MEMBER, POST=ACT)
def notes_view(request, ctx, ref):
    project = ctx.project_or_refusal()
    if not ctx.offered:
        raise QueveError(404, t("The project does not offer this service."), "not_offered")
    ...
```

`service.route` takes the permission of each method. A method without one answers 405.

| Argument | What it says |
|---|---|
| `project="ref"` | The parameter of the address that names the project. `""`: the address does not name it, and it is the one of the caller |
| `keys=True` | It accepts the key of a user, from a program. By default, only the page can call |
| `person=True` | Only on behalf of a person |
| `max_upload_mb=5` | How large its files can be, if it is less than `max_body_mb` of the manifest |
| `delegate` | When to ask for the token that pays the models: `"auto"` by default, and there is rarely a reason to change it |

`deferrable`, `estimate` and `reserve` are for a platform that can call a route later. This one cannot: a request with
`Prefer: respond-async` to a route of a service is answered at once. Use a [type of job](#jobs).

| Permission | Who has it |
|---|---|
| `MEMBER` (`projects:member`) | Every user of the project, to read |
| `ACT` (`projects:act`) | Every user of the project, to use it |
| `"projects:read"`, `"projects:write"` | Who manages the project, only from its page: the owner and the editors, and each user in their personal project. Never a program |

Two addresses are usual. Both are under `/api/queve/v1/`:

- `projects/<str:ref>/<service>`: it names the project.
- `<service>`, with `project=""` and `keys=True`: simpler for a program, because the key already says the project.

A request has up to 20 MB, or up to what `max_body_mb` adds if it brings files. Over that, 413 `too_large`. The cookies of the session never
reach a view.

### Helpers of `queve_service.http`

| Function | What it does |
|---|---|
| `ok(body, status=200, **headers)` | The answer in JSON |
| `json_body(request)` | The object of the body, or 400 |
| `check_keys(body, allowed)` | 400 if there is a field that is not known |
| `require_open(project)` | 409 if the project is not open |
| `when(value)` | A date in ISO 8601 |

`queve_service.pagination` gives a list in pages, with `limit` and `cursor` in the address, and `has_more` and `next_cursor` in the answer:

```python
page = paginate(Note.objects.filter(project_id=project.id), request.GET, descending=True)
return ok(page.body([as_json(note) for note in page.items]))
```

`queve_service.forms` describes a form of Django in JSON (`form_schema`), and its errors by field (`errors_json`).

### Errors

One hierarchy, in `queve_service.errors`. A route and a call from the platform turn any of them into an answer.

| Error | What it is |
|---|---|
| `QueveError(status, message, code)` | What the service refuses |
| `Refused` | What the platform refused, with its status and its message |
| `Unavailable` | The platform or the model does not answer: 503 |

## The context

`ctx` says who calls. It comes from a credential that the platform has checked, never from what the request says of itself.

| Member | What it is |
|---|---|
| `ctx.person` | `subject`, `name` and `email`. `subject` identifies them. The name and the email may be empty, as for a program of queve-nano |
| `ctx.project`, `ctx.project_or_refusal()` | `id`, `ref`, `name`, `personal`, `offers(service)`… The second one answers the error if there is none |
| `ctx.role` | `owner`, `member` or `None`. An editor of a project of queve-nano is an `owner` here |
| `ctx.may(permission)` | Whether the caller has another permission |
| `ctx.offered`, `ctx.offer_refusal` | Whether the project offers the service, and why not |
| `ctx.person_only()` | 403 if nobody acts |
| `ctx.via` | How they call: `context`, from a page; `key`, a program; `link`, a signed link |
| `ctx.models`, `ctx.api`, `ctx.files` | The models, the API of the platform and the files of the user, all on their behalf |

## The models

`ctx.models` asks on behalf of the user, who pays in their project. Without `model`, it is the default one of the use.

| Method | What it gives |
|---|---|
| `chat(messages, **params)` | The text of the answer |
| `stream(messages, **params)` | `{"delta": text}` for each piece, and `{"usage": …}` at the end |
| `complete(body)` | A whole request of `/chat/completions`, as it is |
| `turn(messages, tools=[…])` | One turn of an agent: `{"reasoning"}`, `{"delta"}` and `{"tool_calls"}` |
| `embeddings(texts)` | The vector of each text |
| `rerank(query, documents)` | How relevant each document is, in their order |
| `speak(text, voice=…, format="mp3")` | Audio |
| `image(prompt, n=1, size=…)` | Images in PNG |
| `default(use)` | The name of the model of a use, for a job |
| `list()`, `details()` | The names of the models, and what each one is |
| `without_reasoning(request, model)` | The fields that ask a model not to reason, if the platform knows them |

Without budget, the caller receives a 422. Over a limit per minute, a 429 with its wait. Other refusals of the model are a 400, and a model
that does not answer is a 503. The view does not have to catch them.

**Nobody pays for a service on its own.** `service.models`, without a person, is refused here with a 401. For something that the service does for who asks,
such as the search of a question, use `service.models_for(ctx)`: here the user pays it.

### Let the user choose

1. In `[[service]]`, `model_needs = { chat = { context = 4096 } }`. It can ask for `context`, in tokens, and for `vision`, `reasoning` and
   `tools`, with `true`. With `chat = {}`, any model to talk is valid. It needs `contract = "1.2"`.
2. In the server, `ctx.models.options("chat")` gives the models that fit, and `ctx.models.pick("chat", chosen)` the one to ask for.
3. In the page, `ModelChooser` of `@queve/ui-kit/models`.

| `pick` | Answer |
|---|---|
| The chosen one does not fit | 400 `model_not_offered` |
| None chosen | The default one |
| None chosen, the default one cannot be used, and there are several | 400 `model_needed` |

If it is not known whether a model fits, it is offered, and `unknown` says what is not known.

## Jobs

A job is for what takes long, or has several steps. Its class inherits from `hooks.JobType`, and is registered with
`service.receiver.job_type(name, Class)`. The [tutorial](tutorial/2-in-the-queue.md) has a complete one.

| Method | When it is called | What it returns |
|---|---|---|
| `order(ctx, fields, files, estimate_only)` | A user orders it | The job that `ctx.api.jobs.create` gives; with `estimate_only`, the parts |
| `on_split(call)` | The part that splits has ended | The parts |
| `on_part_done(call)` | Each part has ended | More parts, or nothing |
| `finish(call)` | All have ended | One last part, or nothing |
| `on_merge(call)` | The last one has ended, or there is none | `hooks.JobUpdate` with the results |
| `describe(call)` | Its page is shown | What `call.aspects` asks: `summary`, `partial`… |

- **`call.job`** is the job. To change it, return a `hooks.JobUpdate(params=…, state=…, results=…)`: writing in `call.job` does nothing.
- **`call.part` and `call.output`** are the part and what it left. `call.jobs.outputs(job_id, kind)` gives all of a kind.
- **`call.jobs.write(job_id, "result/notes.txt", data)`** writes a file of the job, and gives its path for `results`.
- **Large files** are read in pieces: `open()`, or `local()` for a temporary file. `read()` has it whole in memory.
- **`order` may receive files.** Each one in `files` is a reference, with `name`, `size` and `content_type`. Give it to the job as it is, with
  `inputs={"input/source": file}`.
- **A call may be repeated.** Doing it twice must give the same.

The parts of the kind `batch.run` are requests to a model, one in each line, as in the Batch API. Their answers come in the same form,
with the same `custom_id`.

Without a person in the request, in an event or a task, name who pays:
`service.api().jobs.create(type, parts=…, on_behalf=(project, subject))`. Use it only to go on with something that the person started.

### How they run here

- **The queue** is in the same process. It keeps each answer as it comes: after a restart, only what is missing is asked.
- **They give way** to who is waiting, with queve-nano: they go with `service_tier: "flex"`.
- **If a model does not answer**, they try again for up to 6 hours.
- **Results and files** are kept for 7 days (`SERVICES_FILES_DAYS`), sealed.
- **There are no prices**: `estimated_cost` and `cost` are `null`. Do not show them as zero. `webhook` and `deadline` are refused.

### What is already done

`ctx.api.jobs.immediate("greeting", params={"characters": 42})`, with a type whose `pattern` is `immediate`, keeps a record of what the
service has just done. Here it charges nothing, and refuses a quantity over `limits` of its `[[job_type.cost]]` with a 400
`implausible_quantity`.

### Steps that are not of a model

Cutting an audio or converting a document is a step of an **executor**, a container with the tools. The step is a function with its
name, in `executor/` of the service:

```python
from queve_common.executors import Context, handler


@handler("notes.count")
def count(ctx: Context):
    out = ctx.output("count.txt")
    out.write_text(str(len(ctx.input.read_text())))
    return out, {"seconds": 1}
```

The part of the job has that name as its `kind`, and `cpu` as its `resource`. `services/media/executor/` is an example. The images are in
`worker/Dockerfile`, which names the executors that each one has, and the container finds them by `SERVICES_EXECUTORS`. Without an executor
for a step, the job is refused with a 501 `step_absent`.

## Events

The platform says what happens, and a service can tell the other ones. What it receives is in `[[consumer]]`, and is registered in the
receiver:

```toml
[[consumer]]
events = ["project.deleting", "person.deleted"]
```

```python
@service.receiver.event("project.deleting")
def project_deleting(event):
    Note.objects.filter(project_id=event.project).delete()
    service.files.delete_project(event.project)
    service.confirm_deletion(event.project, event.id)
```

| Event | When it comes here |
|---|---|
| `project.deleting` | The project no longer exists in queve-nano: within 5 minutes. With `fixed`, only with the command `forget` |
| `person.deleted` | The administrator runs `forget` |
| `member.removed` | A user who has left a project signs in again |
| `member.added` | That user is back in the project |

Two are compulsory:

- **`project.deleting`**, for a service with data of projects. It deletes them and confirms it. With `hooks = ["remaining"]` and
  `@service.receiver.remaining`, it says how many are left: the project does not end while there are any.
- **`person.deleted`**, for a service with a column `PersonId`. It deletes what is only of that person, and calls
  `service.forget_person(event.subject)`, which empties the rest of the columns.

The administrator can say that a project or a person is gone:

```bash
docker exec ai-services python -m django forget --project <its identifier or its name>
docker exec ai-services python -m django forget --person <the identifier of the person>
```

`ai-services` is the name of the container in the [tutorial](tutorial/4-your-own-service.md#see-it-whole).

**To send one**, declare it in `[[event]]`, with the type of each field in `data`, and call `service.emit("note.changed", project, {…})`. It goes out when the
transaction ends. If the platform does not answer, the SDK tries again. Send identifiers and states, never content.

An event can come twice. The second time must change nothing.

## Tasks and checks

| Manifest | Code | What it is |
|---|---|---|
| `[[periodic]]` | `@service.receiver.periodic("<name>")` | A function without arguments, called every 5 minutes (`SERVICES_PERIOD`) |
| `[[check]]` | `@service.receiver.check("<name>")` | It receives the time and returns `(status, text)`: 0, well; 1, worth a look; 2, wrong. A change goes to the log of the container |

A task that goes through many projects uses `queve_common.passes.each`: what fails with one does not stop the others.

## Files and data

### Its data

- **The project and the person** are columns `ProjectId()` and `PersonId()`, of `queve_service.ids`. There are no foreign keys out of the
  service.
- **A transaction** names its database: `transaction.atomic(using=Note.objects.db)`.
- **Sealed columns**, for what people write: `SealedTextField` and `SealedJSONField`, of `queve_service.fields`. `owner` names a method of the
  model that gives the project and the person. `prefetch_keys(queryset)` asks for the keys of many rows at once.
- **Migrations** only add: tables, and columns that can be null or have `db_default`.

Here the database is SQLite, or PostgreSQL with `SERVICE_DATABASE_URL`. All the services of the container share it.

### Its files

`service.files` keeps files of a project, sealed: `save(project, path, data, subject=…)`, `read`, `open`, `size`, `exists`, `delete`,
`delete_project`, `total`, and `response` for the answer of a view.

### The files of the user

`ctx.files.given(request, "file")` gives the ones of a form, and also the ones that the request names in `file_id`. Use it in every route that
receives files: nobody has to upload them twice. `ctx.files.get(id)` gives one, and `ctx.files.keep(upload)` keeps one.

### Links that open by themselves

A browser asks for an image or a download without the token. Give it `ctx.api.link(path)`, a signed link for that user and that address.
The route receives `ctx.via == "link"`. If the file ends before, say when: `ctx.api.link(path, until=…)`.

## The API between services

A service never imports another one. The one that offers registers a route, and adds `service.peer_urls()` to the `urlpatterns` of its
`internal.py`:

```python
@service.peer_route("notes", callers=("chat",))
def notes(request, call):
    ctx = call.context(request.GET["project"])
    ...
    return {"notes": […]}
```

The one that asks declares it with `uses = ["service:notes"]`:

```python
service.peer("notes").get("notes", ctx=ctx, params={"project": ctx.project.id})
```

With `ctx`, it asks on behalf of the user. Without it, as the service, and `call.context` is refused. These addresses are not published.

## Settings and features

```toml
[[setting]]
name = "NOTES_MAX"
description = "How many notes a project can have"
default = "100"

[[feature]]
name = "notes_export"
variable = "FEATURE_NOTES_EXPORT"
default = false
description = "Export the notes"
```

- `service.setting("NOTES_MAX")` gives the value of the environment, or the default one. The name starts with that of the service. A setting
  that is not in the manifest is an error.
- A secret has `secret = true` and no default. Nobody creates it here: put it in the environment of the container.
- `queve_service.features`: `enabled("notes_export")`, and `require("notes_export")`, which answers 404 `feature_disabled`.
- What changes with use is not a setting: it goes in the database.

## Pages

A page is an element of HTML, which the frame mounts. The [tutorial](tutorial/3-with-a-page.md) has one. Its context has:

| Member | What it is |
|---|---|
| `project` | `id`, and perhaps `address` and `name` |
| `apiBase` | The base of the API, `/api/queve/v1` |
| `getToken()` | The token of the user, for this service in this project. Ask for it in each request |
| `navigate(url)` | Goes to another page |
| `theme`, `language` | How it is shown |
| `capabilities` | What the platform has. Use `offers(context, "jobs@1")` |

`@queve/ui-kit` has what the pages share:

| Module | What it has |
|---|---|
| `component` | `defineComponent(tag, attributes, paint)` |
| `context` | The type of the context, and `offers` |
| `client` | `client(context)`: the API, with the token |
| `load` | `useLoad`, which ignores an answer that comes too late |
| `portal` | Messages, fields and their errors |
| `fields` | A form that the API describes |
| `models` | `ModelChooser` |
| `jobs`, `credits`, `icons` | The pieces of a job, the format of the credits, and the icons |
| `own-page` | `startOwnPage`, for a whole page |
| `texts` | `t` and `addTexts` |
| `testing` | A simulated server, for the tests |

- **The versions** of React, `@queve/ui-kit` and the tools are those of `frontend/package.json`.
- **After changing `package.json`**, write its lock again. It needs `ui-kit/` next to it, so do it in a copy:

    ```bash
    copy=$(mktemp -d)
    cp -r services/hello/frontend/. "$copy/"
    cp -r frontend/ui-kit "$copy/"
    (cd "$copy" && npm install --package-lock-only)
    cp "$copy/package-lock.json" services/hello/frontend/
    ```

- **The build** writes `page.js` in the directory of `QUEVE_SERVICE_OUT`. The image does it, and the service never keeps it.

### Whole pages

For what does not fit inside the frame, with `capabilities = ["own-pages@1"]`:

```python
from queve_service import pages


@service.page()
def note_page(request, ref, note):
    return pages.Page(element="queve-note", script="notes/note.js", title=t("A note"), attributes={"note": note})
```

It is the same for everybody, because a service does not see the session. Its script calls `startOwnPage(node)`, which mounts the element with
the token of the user. `services/documents/pages.py` is an example.

## Texts

| | Python and the manifest | A page |
|---|---|---|
| In the code, in English | `t("There are {0} notes.", n)` | `t("There are {0} notes.", n)` |
| Where `t` comes from | `t = texts_of(__file__)`, of `queve_common.texts` | `src/texts.ts`, with `@queve/ui-kit/texts` |
| In Spanish | `locale/es.json`, next to the module | `src/locale/es.json` |
| The language | That of the request: `?lang=`, the cookie `queve_language`, or the browser | `lang` of `<html>` |

- **The catalogue** has each text in English, with its translation: `{"text in English": "the same text in Spanish"}`.
- **A text without translation** is said in English.
- **Out of a request**, as in a job, the language is `QUEVE_LANGUAGE`, English by default.
- **Use double quotes** and a fixed text. `scripts/check_texts.py` does not find the others, nor an f-string.
- **A constant of a module** is read before any request. Keep it in English, and translate it when it is said:

    ```python
    def later(text: str) -> str:
        return text


    LABELS = {"draft": later("Draft"), "done": later("Done")}
    label = t(LABELS[state])
    ```

- **The name, the note and the titles of the manifest** go in the catalogue too. The check does not see `result_labels`: name its texts in a
  comment, `# later("Summary")`.
- **What the models are told** does not.

`scripts/check_texts.py` fails if a text has no translation, if a translation is of a text that nobody says, or if their `{0}` are not the same:

```bash
python3 scripts/check_texts.py
```

## Tests

```bash
scripts/test.sh                     # everything
scripts/test.sh hello summary_now   # some services
scripts/test.sh web                 # the pages, and the frame
```

`scripts/test.sh` runs each service with the SDK and nothing else of the platform, on SQLite. To pass arguments to pytest, run it by hand:

```bash
name=hello
PYTHONPATH=services DJANGO_SETTINGS_MODULE=queve_service.standalone.settings_test QUEVE_SERVICE=$name QUEVE_LANGUAGE=es \
  uv run --no-project --python 3.13 --with-requirements packages/queve-service-sdk/requirements.txt \
  --with-editable packages/queve-common --with-editable packages/queve-service-sdk \
  python -m pytest -p no:cacheprovider --rootdir services/$name --confcutdir services/$name services/$name/tests \
  -m "not queve and not registered" -k project
```

If the service has a `requirements.txt`, or one in `tests/`, add each one with `--with-requirements`. The tests marked `queve` and
`registered` need another platform, and do not run here.

### The double of the platform

The fixture `queve` answers all that the SDK asks. It is strict: it refuses what the manifest does not declare, and a request that does not
follow the contract.

| To | Use |
|---|---|
| Know who calls | `queve.project`, `queve.person`, `queve.token` (a page), `queve.key` (a program) |
| Add people and projects | `queve.open_project(id, services=[…])`, `queve.join(person, project, role)`, `queve.leave(…)`, `queve.token_of(person, project)`, `queve.key_of(…)` |
| Program a model | `queve.models.answer("chat", "…")`, `.refuse("chat", 422, "…")`, `.unavailable()`, `.allow()` |
| See what was asked | `queve.models.calls`, `queve.requests`, `queve.events`, `queve.deletions`, `queve.audits` |
| Send an event | `queve.emit("project.deleting", project)` |
| Order a job, and run it | `queve.order(type, fields, files)`, `queve.run(job, outputs)`; `failed={seq: "error"}` for the parts that fail |
| See a job | `queve.jobs`, `queve.parts`, `queve.files` |
| Upload a file | `queve.upload(data, name)` |
| Program another service | `queve.peer("notes", "GET", "notes", {…})`; its calls are in `queve.peer_calls` |
| Turn a feature on or off | `queve.feature("notes_export", False)` |
| Take a capability away | `queve.lack("jobs@1")` |

The double has all the capabilities, also [those that this platform lacks](README.md#what-this-platform-has). Test your service without them too,
with `queve.lack`.

For the part of the adapter and the container, the tests are in `platform-adapter/tests/`.
