# 1. At once: a route that asks a model

`services/summary_now/` is the smallest AI service: one route, `POST /api/queve/v1/summary_now`, which receives a text, asks the model
of the chat for a summary, and returns it. It keeps nothing and has no page.

## The files

A service is a Django application, in a directory with its name: lowercase letters, digits and `_`.

| File | What it is |
|---|---|
| `queve-service.toml` | The manifest: what the service is, and what it needs |
| `service.py` | The service: its route |
| `urls.py` | The address of its route |
| `internal.py` | The addresses by which the platform calls the service |
| `apps.py` | Imports `service.py` when the process starts |
| `openapi.yaml` | The description of its route |
| `locale/es.json` | Its texts in Spanish |
| `tests/` | Its tests, with the double of the platform |

## The manifest

The platform reads the manifest without importing the service.

```toml
manifest = 1
contract = "1.0"
```

`manifest` is the format of the file. `contract` is the version of the contract that the service needs: the process does not start with
a service that asks for a newer one than that of the SDK.

```toml
[[service]]
id = "summary_now"
name = "Summarize by API"
group = "Tutorial"
order = 1010
web = false
api = true
note = "A program sends a text and gets its summary at once."
# What it asks of the public APIs of queve: the model of the chat. Its tests may ask the double of queve only this.
uses = ["chat"]
```

- **`web = false`, `api = true`**: it has no page, and programs can use it.
- **`uses`**: the models that it asks for, by their use. `chat` is the model to talk. The platform does not offer a service if it has no
  model for one of its uses. In the tests, the double refuses anything that is not here, and says what to add.

`[[route]]` names the addresses of its API. The [reference](../reference.md#the-manifest) has all the fields.

## The service

```python
service = Service(SERVICE)
t = texts_of(__file__)
```

`Service` is the service in the SDK: its name, said once. `t` translates [the texts](#the-texts).

```python
def messages(text: str) -> list[dict]:
    """What the model is asked: the instruction, and the text."""
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]


def text_of(body: dict) -> str:
    text = str(body.get("text", "")).strip()
    if not text:
        raise QueveError(400, t("The text to summarize is missing («text»)."), "missing_text")
    if len(text) > MAX_TEXT:
        raise QueveError(400, t("The text has {0} characters; at once, {1} are summarized at most.", len(text), MAX_TEXT),
                         "text_too_long")
    return text
```

`PROMPT`, above them in the file, is what the model is told. An error is `QueveError(status, message, code)`. The route turns it into the
error of the API: `{"error": {"message", "type", "code"}}`. The message is for a person, in their language. The code is for programs, and
it never changes.

```python
@service.route(project="", keys=True, person=True, POST=ACT)
def summary_view(request, ctx):
    project = ctx.project_or_refusal()
    if not ctx.offered:
        raise QueveError(404, t("The project does not offer «Summarize». {0}", ctx.offer_refusal).strip(), "not_offered")
    require_open(project)
    body = json_body(request)
    check_keys(body, ("text",))
    text = text_of(body)
    # A refusal of the model (the quota of the person, their limit) or the model not answering: the SDK gives it back
    # as queve said it, with its status.
    summary = ctx.models.chat(messages(text), max_tokens=MAX_TOKENS).strip()
    return ok({"summary": summary, "characters": len(text)})
```

Before the view runs, `@service.route` asks the platform who calls. The view receives the answer in `ctx`, its **context**: the user,
their project, their role and what they may do. Without a valid key, the caller receives a 401 and the view does not run.

| Argument | What it says |
|---|---|
| `POST=ACT` | The permission of each method. `ACT` is to use the project; `MEMBER`, to read what any member reads. Another method answers 405 |
| `keys=True` | It also accepts the key of a user, from a program. Without it, only the page of the service can call |
| `project=""` | The address does not name the project: it is the one of the key |
| `person=True` | Only on behalf of a person |

Inside the view:

- **`ctx.project_or_refusal()`** gives the project, or answers why the caller cannot use it.
- **`ctx.offered`** says whether the project offers the service, and `ctx.offer_refusal` why not.
- **`json_body` and `check_keys`** read the body. A field that is not known is a 400.
- **`ctx.models.chat(...)`** asks the model of the chat on behalf of the user. If the platform refuses, the caller receives the same
  status: 422 without budget, 429 over a limit per minute, 503 if the model does not answer. The view does nothing for it.

**The service does not count anything.** What the model spends is charged to the user in their project, as if they had asked for it
themselves.

## The addresses

```python
urlpatterns = [
    path("api/queve/v1/summary_now", service.summary_view, name="api_summary_now"),
]
```

`internal.py` has the calls from the platform to the service, such as the events:

```python
urlpatterns = service.service.hook_urls()
```

Every service needs it, also if it registers nothing: with some events, the SDK forgets what it keeps of a user or a project.

## The texts

The code has its texts in English, inside `t(...)`. `locale/es.json`, next to the module, has each one in Spanish:

```json
{
  "The text to summarize is missing («text»).": "<the same text in Spanish>"
}
```

`{0}` is the first value, `{1}` the second one. The language is that of each request. Do not use an f-string inside `t(...)`: its text is
different each time, and it is not in the catalogue. Check that none is missing:

```bash
python3 scripts/check_texts.py services/summary_now
```

What the models are told does not go in the catalogue.

## The tests

The fixture `queve` is a double of the platform. It has a project (`queve.project`), a person (`queve.person`), the token of their page
(`queve.token`) and their key (`queve.key`), and it remembers what the service asked. A test looks like this:

```python
def summarize(client, queve, text):
    return client.post("/api/queve/v1/summary_now", {"text": text}, content_type="application/json",
                       HTTP_AUTHORIZATION=f"Bearer {queve.key}")


def test_the_model_summarizes_for_the_person(client, queve):
    queve.models.answer("chat", "A short summary.")
    answer = summarize(client, queve, "A long text.")
    assert answer.json() == {"summary": "A short summary.", "characters": 12}
    [asked] = queve.models.calls
    assert asked.model == "llm-chat"
    assert queve.model_auth == [f"delegated-{queve.person}-{queve.project}"]
```

`queve.models.answer` programs the answer of the model; without it, the model repeats what it is asked. The last line checks that the
model was asked on behalf of the person, who is the one that pays.

What the platform refuses is programmed too:

```python
def test_what_the_models_refuse_reaches_the_caller(client, queve):
    queve.models.refuse("chat", 422, "You have used up your budget.")
    answer = summarize(client, queve, "A long text.")
    assert answer.status_code == 422
    assert answer.json()["error"]["message"] == "You have used up your budget."


def test_only_in_a_project_that_offers_it(client, queve):
    queve.open_project(queve.project, services=[], api=[])
    assert summarize(client, queve, "A long text.").json()["error"]["code"] == "not_offered"
```

The tests of the service are in `services/summary_now/tests/test_service.py`. Run them:

```bash
scripts/test.sh summary_now
```

The tests read the texts in Spanish, with the catalogues. To check a text, compare it in that language or, better, check the code of the
error.

## Try it

Start the service alone, with the double of the platform:

```bash
export PYTHONPATH=services DJANGO_SETTINGS_MODULE=queve_service.standalone.settings
export QUEVE_SERVICE=summary_now STANDALONE_DB=/tmp/summary_now.sqlite3
alone=(uv run --no-project --python 3.13 --with-requirements packages/queve-service-sdk/requirements.txt
       --with-editable packages/queve-common --with-editable packages/queve-service-sdk)
"${alone[@]}" python -m django migrate
"${alone[@]}" python -m django runserver 127.0.0.1:8010
```

And ask it from another terminal. `sk-standalone` is the key of its only user:

```bash
curl http://127.0.0.1:8010/api/queve/v1/summary_now -H 'Authorization: Bearer sk-standalone' \
  -H 'Content-Type: application/json' -d '{"text": "A text to summarize."}'
```

The simulated model repeats the text. To ask a real one, run the service
[in the container](4-your-own-service.md#see-it-whole).

Next: [2. In the queue](2-in-the-queue.md).
