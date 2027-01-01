# Tutorial: write an AI service

Three complete services do the same thing, **summarize a text**, and each one adds something to the previous one:

| Part | Service | What it adds |
|---|---|---|
| [1. At once](1-at-once.md) | `services/summary_now/` | A route of the API that asks a model for the summary |
| [2. In the queue](2-in-the-queue.md) | `services/summary_queue/` | A type of job, for long texts |
| [3. With a page](3-with-a-page.md) | `services/summary_page/` | A page in React: the summary while the model writes it, the choice of the model, and the list of jobs |
| [4. Your own service](4-your-own-service.md) | `services/hello/`, the template | Your service, from the template to the container |

Each part only explains what is new. If you prefer to see something working first, start with part 4.

## Before you start

You need the repository, [uv](https://docs.astral.sh/uv/) and `rsync`. For the pages, also Node.js and `npm`. You need neither a GPU nor
Docker: the SDK has a double of the platform, with simulated models.

Run every command from `ai-services/`:

```bash
cd ai-services
scripts/test.sh summary_now summary_queue summary_page
```

It ends with one line for each service, and `ok` in all of them.
