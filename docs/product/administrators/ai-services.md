# AI services

Applications that users open from their project: experts that answer from documents, notebooks, a chat for each project, transcription and others. [The guide for users](../users/ai-services.md) says what each one does.

**They are optional**, and none is installed if you do not choose it. They need the [AI services edition](editions.md), with its chat on (`CHAT=yes`), because they keep their data in its databases.

## Install them

1. Choose [their address](#their-address).
2. Write the services that you want in `.env`, with [the models that they use](#the-model-of-each-use):

    ```bash
    SERVICES_DOCUMENTS=yes
    SERVICES_FILES=yes
    SERVICES_CHAT=yes
    SERVICES_URL=https://services.example.org
    SERVICES_MODELS=chat=qwen3-8b,embedding=bge-m3,rerank=bge-reranker-v2-m3
    ```

3. Run `./queve-nano start`.

Each project has now a tab, *AI services*, in the page of the projects. When installing, they are also parameters, such as `--services-documents yes`.

| Option | What users have | What it starts |
|---|---|---|
| `SERVICES_DOCUMENTS` | [Experts](../users/experts.md), [notebooks](../users/notebooks.md) and [many documents at once](../users/documents.md), from Markdown and text | `services-documents` |
| `SERVICES_FILES` | The same, also from PDF, Word, PowerPoint, Excel and web pages. It needs `SERVICES_DOCUMENTS` | `docling` and `pdf-render` |
| `SERVICES_CHAT` | [A chat in each project](../users/project-chat.md), with its skills and its MCP servers | `librechat` and `services-entry` |
| `SERVICES_MEDIA` | [Images, speech, transcription, music and video](../users/media.md), the ones that have a model | `services-media` |
| `SERVICES_EXAMPLES` | The ones of the [tutorial for developers](../../development/ai-services/tutorial/README.md). Do not install them for your users | |

With any of them there is also `services`, which has their pages and their queue.

To remove one, write `no` and run `./queve-nano start`. Its data is kept, and comes back if you choose it again.

**With `SERVICES_DOCUMENTS` and without `SERVICES_FILES`**, users can upload a PDF, but it fails and says what is missing. Tell them, or install both.

### What they take

Measured with little use, and documents of some pages:

| | Disk | Memory |
|---|---|---|
| `services` | 0.5 GB | 0.1 GB, and 0.35 GB with the documents |
| `services-documents` | 0.5 GB | Up to 0.25 GB |
| `docling` | 7.6 GB, and 0.6 GB of the model of the formulas | 1.3 to 1.8 GB, and 8 GB at most |
| `pdf-render` | 2.3 GB | 0.2 to 0.9 GB, and 2 GB at most |
| `librechat` | | 0.5 GB |
| `services-media` | 1.6 GB | Almost nothing at rest, and more when it joins a video |

- None of them uses a GPU: only the models do.
- `docling` uses up to 4 processors. A PDF of 120 pages with tables takes 7 minutes with them.
- The first time, it downloads the model of the formulas from Hugging Face. Without a way out to the Internet, the formulas are not written, and everything else works.

## Their address

They need a name or a port of their own: they cannot be a path of the address of the platform.

=== "Another name"

    ```bash
    BASE_URL=https://ai.example.org
    SERVICES_URL=https://services.example.org
    ```

    In your DNS, the new name has to point to the same machine:

    ```text
    services.example.org.  300  IN  CNAME  ai.example.org.
    ```

=== "Another port"

    ```bash
    BASE_URL=https://ai.example.org
    SERVICES_URL=https://ai.example.org:8443
    ```

    It does not need anything in the DNS. Open the port in your firewall.

The certificate is of the same kind as [the one of the platform](install.md#certificate):

- **`letsencrypt`**: it is asked for by itself. The new name must already point to the machine.
- **`files`**: `tls.crt` has to be valid also for the new name. This says which ones it has:

    ```bash
    openssl x509 -in certificates/tls.crt -noout -ext subjectAltName
    ```

- **`internal`**: browsers do not know it, and ask in each address.

In a trial the address is `https://127.0.0.1:8444`, without writing anything.

> [!WARNING]
> Choose it before your users begin. If you change it later, **each one finds their chat of the projects empty**, because it knows them by that address. Everything else goes on.

## The model of each use

`SERVICES_MODELS` says which model does each thing, with its name in [LiteLLM](models.md), or an alias:

```bash
SERVICES_MODELS=chat=qwen3-8b,embedding=bge-m3,rerank=bge-reranker-v2-m3,tts=qwen3-tts,stt=cohere-transcribe
```

| Use | For | Without it |
|---|---|---|
| `chat` | The chat, the summaries and the materials of the notebooks. Compulsory | `services` does not start |
| `agent` | The answers of the experts and of the notebooks | The one of `chat` |
| `reasoning` | *Chat with the reasoning model*, in the chat of the projects | It is not in the list |
| `embedding` | Searching by meaning in the documents | It only searches by words: it does not find what is said in another way |
| `rerank` | Putting in order what was found | The order is less precise, and nothing warns when no passage is like the question |
| `image` | The images | They are not offered |
| `tts` | The speech, the narration of the videos, and the audio of the notebooks | They are not offered |
| `stt` | The transcription | It is not offered |
| `video-480p`, `video-720p` | The video, in each quality | It is not offered, or only the other one |
| `music` | The music, and the one in the background of the videos | It is not offered |

- **Without the option**, `chat` is the model of [the engine of this machine](install.md#engine), and there are no others. If there is no engine, you have to write it.
- **The model of `agent` must be able to call tools**: the experts search in the documents with them.
- **A vLLM that you started by hand needs `--scheduling-policy priority`**, as for [the batches](engines.md#an-engine-that-is-not-in-the-list). Without it the chat works, and the jobs fail.
- **If you change the one of `embedding`**, the documents that there are go on being searched, but only by words. Who manages each expert has to publish them again.
- **A project with only some models** needs the ones of the service among them. If not, its card says which one is missing.

[Models for one task](one-task-models.md#search) explains how to start `embedding` and `rerank`, and [Images, audio and video](images-and-audio.md), the others.

### When a model is missing or its GPU is off

`./queve-nano services` says how each service is, and why:

```text
SERVICE      STATE            WHAT IT LACKS
chat         works
experts      worse            rerank: bge-reranker-v2-m3 (no machine has it now)
image        waits for a GPU  image: flux2-klein (no machine has it now)
video        not offered      video-*: no model in SERVICES_MODELS
```

| State | What users find |
|---|---|
| `works` | Everything |
| `worse` | The service, without something. A warning tells the owners and the editors of each project what |
| `waits for a GPU` | They can order it all the same, and the page says that it will be done when there is a GPU. The job waits, without a limit for what is not a batch, and up to 7 days for video, music, long speech and many images |
| `stopped` | They can open it and see what they have, such as their conversations, with a warning. It does not answer until there is a GPU |
| `not offered` | Nothing. Only the owners and the editors see that it exists |

- **A GPU that is off for some minutes changes nothing**: users are told after 2 minutes.
- **You do not have to restart anything** when a GPU comes back. If you add a model for a use that had none, write it in `SERVICES_MODELS` and run `./queve-nano start`.
- **The owners of a project see the same** where they choose what the consumers can use.

### Voices

`SERVICES_VOICES` has the voices of the model of `tts`, with the name that users see. The first one is the default. The audio of the notebooks uses the first two:

```bash
SERVICES_VOICES=vivian=Vivian,ryan=Ryan
```

Write only the ones that [your model has](images-and-audio.md#speech). Without the option, nobody can choose, and the request does not say any voice.

### How much fits in the chat

With `SERVICES_CHAT` and `SERVICES_DOCUMENTS`, the chat says how much of a document fits in the conversation. For it, write the tokens of context of each model. Without it, it counts 8,192:

```bash
SERVICES_CONTEXTS=qwen3-8b:32768
```

### Models that see images

`SERVICES_VISION` says which ones they are. They read the scanned pages and describe the figures of the documents, and the chat lets users attach images to them:

```bash
SERVICES_VISION=qwen3-vl-8b
```

> [!IMPORTANT]
> Without one, the scanned pages are read by an OCR that is fine with what is printed, and not with what is written by hand.
>
> A model that is in `SERVICES_CONTEXTS` and not in `SERVICES_VISION` cannot receive images in the chat.

### Video, music, and what waits

Video and music are only made in [batches](batches.md), so they need `BATCHES=yes`. So do the files with many images, and the speech of more than 1,000 characters. Each one waits 24 hours at most.

### What a model needs in each request

An image of Z-Image Turbo takes many times longer [without its options](images-and-audio.md#images). `SERVICES_MODEL_OPTIONS` has the ones of each model, by its name, in one line:

```bash
SERVICES_MODEL_OPTIONS={"z-image-turbo": {"num_inference_steps": 9, "guidance_scale": 0.0}, "wan-video": {"num_frames": 81, "fps": 16}}
```

`SERVICES_REASONING` has the models that reason, separated by commas. In the materials of the notebooks they are asked not to, because their answer would arrive cut.

If the vectors of the model of `embedding` do not have 1,024 numbers, write how many in `compose.override.yaml`, in the directory of the installation, and run `./queve-nano start`:

```yaml
services:
  services:
    environment:
      DOCUMENTS_EMBEDDING_DIMENSIONS: "768"
```

## MCP servers

The owners and the editors of a project can add [MCP servers](../users/project-chat.md#mcp-servers) to its chat, **only of the domains that you write**. Without any, nobody can add one:

```bash
SERVICES_MCP_DOMAINS=mcp.example.org,library.example.org
```

A domain also allows the ones below it. What a user writes can leave the platform to these servers, so write only the ones that you trust.

## Who can do what

| | Owner and editor | Consumer |
|---|---|---|
| Use the experts and the notebooks that are shared with the project | ✅ | ✅ |
| Use the other services of the project | ✅ | Only the ones that an owner chooses, in *People* |
| Create and change experts, notebooks, skills and MCP servers | ✅ | ❌ |

- **Everybody does all of it in their personal project.**
- **A consumer who cannot create keys also uses them.** The platform gives the key to the services, and the person never sees it.
- **Each one pays what they ask, in the project that they opened**, with the same limits as with a key. What is spent is in [LiteLLM](projects.md#see-the-spend).
- Who leaves a project, or is disabled, cannot use them in it from that moment.
- **The projects with sensitive data**, created with `--trusted-nodes`, cannot use any service.
- The experts cannot be public: there are no answers for who has no account.

You do not have to register anything: the services are already an [application](applications.md) of the platform, that users do not have to accept.

## Where the data are

| What | Where |
|---|---|
| The text of the documents, the notebooks, the skills and the jobs | The database `services`, in `documentdb` |
| The conversations of the chat of the projects | The database `ProjectChat`, in `documentdb` |
| The files that users upload, the results of the jobs, and the keys that open the data | The volume `services` |
| The files and the images of the chat of the projects | The volumes `services-chat-uploads` and `services-chat-images` |

**All of it is in [the copies](operate.md) of `./queve-nano backup`**, and of `upgrade`. So that it is of the same moment, the AI services stop while it is copied, and nobody can use them. The rest of the platform goes on.

The copy also has the `.env`, with the secret that opens the keys: protect it.

### How long they are kept

| What | How long |
|---|---|
| The experts and the notebooks | Until somebody deletes them |
| The documents that are converted | 30 days from the last use, and 200 MB for each person in each project. The ones of the team of a project, 200 MB for all of them |
| The results of the jobs, and their files | 7 days, and 5 GB for each person in each project |
| The conversations of the chat of the projects, with their files, and the ones with the experts and the notebooks | 90 days from the last use, or `SERVICES_CONVERSATION_DAYS` |

- **If you delete a project**, its data is deleted from the services in some minutes.
- **What is ordered in a batch**, such as the text of a video, also stays in the [batches](batches.md), without encryption, for the days that they keep.
- **If you delete a user in Keycloak**, the services do not know it. Delete what was only theirs with their *ID*, that is in their page of Keycloak. Do it before you delete them:

    ```bash
    docker compose exec services python -m django forget --person 0b9f7c52-3a41-4d0e-9a77-5f2f6c1f8e10
    ```

## If something fails

- `./queve-nano logs services` has the messages of the services, without what users write.
- **`services` does not start**: a use is not well written in `SERVICES_MODELS`, or `chat` is missing. The log says it.
- **A service is not in the tab**: it has no model, or its option is `no`.
- **A document fails**: `./queve-nano logs docling`. With little memory, it is the first one that stops.
