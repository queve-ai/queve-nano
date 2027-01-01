# 4. Your own service

From the template to your service in the container. The template is `services/hello/`: a user writes a name, a model greets that person, and
the greeting is kept. It has data of its own, a page and a type of job.

## Create it

Choose a name with lowercase letters, digits and `_`:

```bash
cd ai-services
scripts/service-dev.sh new my_notes
scripts/service-dev.sh test services/my_notes
```

Its tests pass, and it still greets. Then, in `queve-service.toml`:

- Change the `name`, the `note` and the `order` of `[[service]]`, and the `title` of `[[page]]`.
- Rename the types of job, `greetings` and `greeting`, also in `service.py` and in the tests. Two services must not have the same one.

## Change it

| To change | File |
|---|---|
| What it does | `service.py`; `PROMPT` is what the model is told |
| Its data | `models.py`, and then [its migrations](#its-data) |
| Its page | `frontend/src/` |
| Its name, its page, its jobs and its models | `queve-service.toml` |
| Its texts in Spanish | `locale/es.json` and `frontend/src/locale/es.json` |
| The description of its API | `openapi.yaml` |

After each change:

```bash
scripts/service-dev.sh test services/my_notes
```

### Its data

The service keeps the project and the person by their identifiers. In `services/hello/models.py`:

```python
class Greeting(models.Model):
    project_id = ProjectId()
    person = PersonId(blank=True)
    name = models.CharField("to whom", max_length=80)
    text = models.TextField("greeting")
    created_at = models.DateTimeField(auto_now_add=True)
```

A service that keeps data has to delete them with their project. The template does it:

```python
@receiver.event("project.deleting")
def project_deleting(event) -> None:
    """Its greetings of the project go, and it says so; twice, without effect."""
    if event.project:
        Greeting.objects.filter(project_id=event.project).delete()
    service.confirm_deletion(event.project, event.id)


@receiver.event("person.deleted")
def person_deleted(event) -> None:
    """The account of a person was deleted: the greetings are of the project, and stay without who asked for them."""
    service.forget_person(event.subject)
```

After a change in `models.py`, write its migration:

```bash
scripts/service-dev.sh migrations services/my_notes
```

## See it alone

It is the fastest way to see a page, with simulated models and without a sign-in:

```bash
scripts/service-dev.sh run services/my_notes
```

Open the address that it says. It is the page without the frame and without its styles. The server starts again when you change a Python
file. With `watch` instead of `run`, the page is also built again after each change: reload it.

## See it whole

With the frame, the jobs and real models, as in the platform. It needs an API compatible with the one of OpenAI, and nothing of queve-nano.

Build the image with the services that you want:

```bash
docker build -f platform-adapter/container/Dockerfile --build-arg SERVICES=my_notes,summary_now,summary_page,summary_queue \
  -t ai-services:dev .
```

Write its settings out of the repository, once. Change the address, the key and the name of the model:

```bash
mkdir -p ~/.config
export ADAPTER_PERSON_KEY=sk-$(openssl rand -hex 16)
install -m 600 /dev/stdin ~/.config/ai-services.env <<EOF
SERVICES_URL=http://127.0.0.1:8091
ADAPTER_SOURCE=fixed
ADAPTER_OPENAI_URL=https://models.example.org/v1
ADAPTER_OPENAI_KEY=<the key of that API>
ADAPTER_MODELS=chat=<the name of a model>
ADAPTER_SECRET=$(openssl rand -hex 32)
ADAPTER_PERSON_KEY=$ADAPTER_PERSON_KEY
EOF
```

And start it:

```bash
docker run --rm --name ai-services -p 127.0.0.1:8091:8000 -v ai-services:/data \
  --env-file ~/.config/ai-services.env ai-services:dev
```

Open <http://127.0.0.1:8091>. The password is the value of `ADAPTER_PERSON_KEY`, which is also the key of the programs:

```bash
curl http://127.0.0.1:8091/api/queve/v1/summary_now -H "Authorization: Bearer $ADAPTER_PERSON_KEY" \
  -H 'Content-Type: application/json' -d '{"text": "A text to summarize."}'
```

- **If you write the secrets yourself**, `ADAPTER_PERSON_KEY` needs at least 16 characters, and `ADAPTER_SECRET`, 32.
- **Keep `ADAPTER_SECRET`.** It seals the data: with another one, the container does not start with the same volume.
- **Without a model**, the SDK has a simulated one. It repeats what it is asked:

    ```bash
    uv run --no-project --python 3.13 --with-editable packages/queve-common \
      python -m queve_common.model_doubles vllm --host 127.0.0.1 --port 8031 --served-model-name llm
    ```

    It only listens on this machine, and the container does not reach it. Use it [without Docker](#without-docker).

All the settings are in `platform-adapter/container/env.example`.

### Without Docker

The same process, with the services of the repository and a simulated model. First, build the frame and the pages:

```bash
out=~/.cache/ai-services/files
mkdir -p "$out/static"
for name in hello summary_page; do
  copy=~/.cache/ai-services/build/$name
  mkdir -p "$copy"
  rsync -a --delete --exclude node_modules --exclude ui-kit "services/$name/frontend/" "$copy/"
  rsync -a --delete frontend/ui-kit/ "$copy/ui-kit/"
  (cd "$copy" && npm ci && QUEVE_SERVICE_OUT="$out/static/$name" npx vite build)
done
copy=~/.cache/ai-services/build/frame
mkdir -p "$copy"
rsync -a --delete --exclude node_modules frontend/ "$copy/"
(cd "$copy" && npm ci && FRONTEND_OUT="$out/static/container" npx vite build --config vite.container.config.ts)
cp -r config/site config/branding "$out/"
cp portal/static/portal.css "$out/static/"
```

Start the simulated model, with the command above. Then, in another terminal, the services:

```bash
export PYTHONPATH=platform-adapter:platform-adapter/container:services DJANGO_SETTINGS_MODULE=services_container.settings
export QUEVE_SERVICES=hello,summary_now,summary_page,summary_queue
export SERVICES_URL=http://127.0.0.1:8091 SERVICES_FILES=~/.cache/ai-services/files
export SERVICE_DB=~/.cache/ai-services/data/services.sqlite3 ADAPTER_DATA=~/.cache/ai-services/data/adapter
export ADAPTER_SOURCE=fixed ADAPTER_OPENAI_URL=http://127.0.0.1:8031/v1 ADAPTER_MODELS=chat=llm
export ADAPTER_SECRET=only-for-development-0123456789abcdef ADAPTER_PERSON_KEY=sk-only-for-development
mkdir -p ~/.cache/ai-services/data
whole=(uv run --no-project --python 3.13 --with-requirements platform-adapter/requirements.txt
       --with-requirements platform-adapter/container/requirements.txt
       --with-requirements packages/queve-service-sdk/requirements-deployed.txt
       --with-editable packages/queve-common --with-editable packages/queve-service-sdk)
"${whole[@]}" python -m django migrate
"${whole[@]}" gunicorn services_container.wsgi:application --bind 127.0.0.1:8091 \
  --worker-class gthread --threads 8 --no-control-socket
```

Open <http://127.0.0.1:8091>, with the password `sk-only-for-development`. Use these values only on your machine.

## Add it to the platform

1. **The image.** The services that it brings are those of the argument `SERVICES`, as above.
2. **The options.** `SERVICES_CHOSEN`, in
   [`module.json`](https://github.com/queve-ai/queve-nano/blob/main/editions/ai-services/services/module.json) of the edition, says which
   services start with each option of the installer. A new service needs its option there, or to be in the list of another one.
3. **Its models.** The administrator names one for each use in `SERVICES_MODELS`. Without one for what it needs, it is not offered.

## If something fails

| What you see | What to do |
|---|---|
| A test says that the service does not say that it uses something | Add it to `uses`, in `[[service]]` |
| `401 invalid_token`, with a good key | The route does not accept programs: add `keys=True` |
| `405 method_not_allowed` | The route has no permission for that method: `@service.route(GET=MEMBER, POST=ACT)` |
| `501 capability_absent` | [This platform does not have](../README.md#what-this-platform-has) what the service asks |
| `501 step_absent` | The job has a step without an executor. See [steps that are not of a model](../reference.md#steps-that-are-not-of-a-model) |
| The service is not in the list | No model of `ADAPTER_MODELS` serves for one of its `uses` |
| A text is in English in a page in Spanish | It is not in the catalogue: run `scripts/check_texts.py` |
