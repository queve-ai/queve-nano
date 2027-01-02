# 3. With a page

`services/summary_page/` has what the [second part](2-in-the-queue.md) has, and **a page** in each project. The user writes a text and sees
the summary while the model writes it, or orders it in the queue and sees how it goes. They can also choose the model.

## The manifest

`web = true` says that it has a page, and `[[page]]` which one:

```toml
[[page]]
path = "summary-page/"
element = "queve-summary-page"
script = "summary_page/page.js"
name = "summary_page"
title = "Summarize"
tab = "services"
```

The page is a **custom element** of HTML. The frame loads `script`, a JavaScript module that defines `element`, and mounts it in
`/p/<project>/summary-page/`. Around it are the project that pays and the menu, which are not yours.

`path` has words with `-`, not with `_`. If a manifest has several services, `service` says which one the page is of.

## The summary in pieces

With `"stream": true`, the route answers with each piece as it comes, in *Server-Sent Events*:

```python
model = ctx.models.pick("chat", str(body.get("model") or ""))
if body.get("stream"):
    return streamed(ctx.models.stream(messages(text), model=model, max_tokens=MAX_TOKENS))
```

```python
def event(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def streamed(answer) -> StreamingHttpResponse:
    """The summary as the model writes it, in Server-Sent Events: {"delta": text} for each piece and {"done": true} at
    the end. The first piece is read before answering: what the model refuses (the quota, a limit) is still an error
    with its status, as without "stream"; what breaks later, {"error": message}, since the answer has already started."""
    first = next(answer, None)

    def events():
        try:
            for piece in itertools.chain([first] if first else [], answer):
                if "delta" in piece:
                    yield event({"delta": piece["delta"]})
            yield event({"done": True})
        except QueveError as e:
            yield event({"error": e.message})

    response = StreamingHttpResponse(events(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"        # the proxy passes each piece on as it comes
    return response
```

`ctx.models.stream` gives `{"delta": text}` for each piece. **The first piece is read before answering**: what the platform refuses at the
start is still an error with its status. What fails later goes as an event, because the status has already been sent.

## The page

`frontend/` is an application of React with its own build:

| File | What it is |
|---|---|
| `package.json`, `package-lock.json` | Its dependencies, with fixed versions. React and the tools have the same versions as `frontend/package.json` |
| `vite.config.ts` | Its build: one module for each `[[page]]`, here `page.js` |
| `src/page.tsx` | Defines the element |
| `src/SummaryPage.tsx` | The page |
| `src/api.ts` | What the page asks |
| `src/texts.ts`, `src/locale/es.json` | Its texts |
| `src/summary.test.tsx`, `src/setup.ts` | Its tests |

`@queve/ui-kit` has the pieces that the pages share. It is in `frontend/ui-kit/`, and it is not published in any registry: each build copies
it next to the page.

```tsx
defineComponent("queve-summary-page", [], (context) => <SummaryPage context={context} />);
```

The element receives its **context**: the project, the base of the API (`apiBase`), `navigate` to go to another page, and `getToken()`.
This gives a token of the user, for this service in this project, which lasts a few minutes. The page never uses the session:

```ts
async function send(context: QueveContext, method: "GET" | "POST", path: string, body?: unknown): Promise<Response> {
  const token = context.getToken ? await context.getToken() : "";
  return fetch(`${context.apiBase}${path}`, {
    method, credentials: "omit",
    headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}),
               ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}
```

Jobs are not asked to the service, but to the API of the jobs, with the same token:

```tsx
const loadJobs = useCallback(async () => {
  const answer = await call<{ data: Job[] }>(context, "GET", `/jobs?type=${JOB_TYPE}`);
  if (answer.error === undefined) setJobs(answer.data.data);
  else setNotice({ kind: "error", text: answer.error });
}, [context]);
```

`offers(context, "jobs@1")` says whether the platform has jobs. Without them, the page does not show that part.

**The page decides nothing.** The API says what cannot be done, and the page shows its message. It has no styles of its own either: the
frame has them.

### The texts of the page

They work as those of Python: in English in the code, inside `t("…")`, and in Spanish in `src/locale/es.json`. `src/texts.ts` adds the
catalogue:

```ts
import es from "./locale/es.json";

addTexts("es", es);

export { language, t } from "@queve/ui-kit/texts";
```

The language is that of the page, `lang` of `<html>`. `scripts/check_texts.py` checks these catalogues too.

## Choose the model

1. **The manifest** says what the service needs of the model. Here, room for a text and its summary:

    ```toml
    model_needs = { chat = { context = 4096 } }
    ```

2. **A route** gives the models that fit, the default one first. `ctx.models.pick`, above, checks the one that the user has chosen:

    ```python
    return ok({"object": "list", "data": [option.json() for option in ctx.models.options("chat")]})
    ```

3. **The page** shows them with `ModelChooser`, of `@queve/ui-kit/models`:

    ```tsx
    <ModelChooser id="summary-model" models={models} value={model} onChange={setModel} disabled={busy} />
    ```

With only one model, it asks nothing. What is not known of a model is said, and it is not guessed.

## The tests

In Python, the answer in pieces. Here the call is made with the token of the page:

```python
import json


def test_the_summary_comes_in_pieces(client, queve):
    queve.models.answer("chat", "A short summary.")
    answer = client.post("/api/queve/v1/summary_page", {"text": "A long text.", "stream": True},
                         content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {queve.token}")
    lines = b"".join(answer.streaming_content).decode().split("\n\n")
    events = [json.loads(line.removeprefix("data: ")) for line in lines if line]
    assert events[-1] == {"done": True}
    assert "".join(event.get("delta", "") for event in events) == "A short summary."
```

The page has tests of Vitest: they mount the element as the frame does, with a context of example and a simulated `fetch`. See
`src/summary.test.tsx`.

```bash
scripts/test.sh summary_page   # Python
scripts/test.sh web            # the pages of all the services, with the check of their types
```

They are built and tested in a copy, in `~/.cache/queve/services-tests/`. Nothing is installed in the repository.

## Try it

With its jobs and inside the frame, [in the container](4-your-own-service.md#see-it-whole).

Next: [4. Your own service](4-your-own-service.md).
