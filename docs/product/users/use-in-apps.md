# Use it from an application

Many applications with AI let you choose where their models are. If one of them can use **an API compatible with OpenAI's**, it can use the models of your platform, and you do not have to
program: a code editor, a chat on your computer, or a tool that automates tasks.

## What it asks for

| The application calls it | What to write | Where it is |
|---|---|---|
| *Base URL*, *API base*, *Endpoint* | `https://ai.example.org/api/openai/v1` | The address of your platform, with `/api/openai/v1` at the end. If the application already adds `/v1`, without it |
| *API key* | `sk-...` | [Create one for this application](projects.md#create-a-key) or, if your platform [does not have that page](README.md#what-you-can-do), ask the administrator for it |
| *Model*, *Model ID* | A name such as `llm-chat` | In [the start page](start.md#what-you-can-do-with-your-key) of your platform: write your key there, and it shows the models that you can use |

If the application has a list of providers, choose *OpenAI Compatible*, or a similar name. With the one that is only called *OpenAI*, some do not let you change the address.

## Where to write it

This is what their own guides said in December 2026. We have tried OpenCode with queve-nano, and not the others:

| Application | What it is | Where |
|---|---|---|
| [OpenCode](https://opencode.ai/docs/providers#custom) | An agent that writes code, in the terminal | In its file `opencode.jsonc`: [copy this one](#opencode) |
| [Open WebUI](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible) | A web chat | *Admin Settings → Connections → OpenAI → Add Connection* |
| [Zed](https://zed.dev/docs/ai/use-api-access) | A code editor | In the settings of its AI providers, one compatible with OpenAI |
| [n8n](https://docs.n8n.io/integrations/builtin/credentials/openai/) | It automates tasks | In the credential of OpenAI, *Base URL* |

For another one, look in its guide for *OpenAI compatible* or *custom base URL*.

### OpenCode

[OpenCode](https://opencode.ai) is an open-source agent that writes and changes code. This is for its version 2: `opencode --version` says yours, and the file of the version 1 is another one.

1. Write this in `~/.config/opencode/opencode.jsonc`, with the address of your platform:

    ```json
    {
      "$schema": "https://opencode.ai/config.json",
      "providers": {
        "nano": {
          "name": "queve-nano",
          "env": ["NANO_API_KEY"],
          "settings": { "baseURL": "https://ai.example.org/api/openai/v1" },
          "discovery": { "format": "litellm" }
        }
      },
      "policies": [
        { "action": "provider.use", "resource": "*", "effect": "deny" },
        { "action": "provider.use", "resource": "nano", "effect": "allow" }
      ]
    }
    ```

2. Start it with your key, in the directory of your project:

    ```bash
    export NANO_API_KEY=sk-...
    export OPENCODE_DISABLE_MODELS_FETCH=1
    opencode
    ```

    With the second line it does not connect to `models.opencode.ai` when it starts, to ask for the list of the models of other companies. You do not need that list.

3. Choose a model with `/models`. It reads the list from the platform, with the context that each model has. Choose it the first time: the one that it proposes may not be a chat model.

To use it in a script, run `opencode models` once before `opencode run`. Until then `opencode run` has no list, and says `Model unavailable`. It says the same when the key is not valid.

> [!IMPORTANT]
> **Do not leave out `policies`.** OpenCode also has models of its own, outside your organization. Without that part, if it does not find the ones of the platform it uses them without asking, and your code goes there.

Choose a model of the type `chat` that can use tools: in [the start page](start.md#what-you-can-do-with-your-key), they are the ones of `tools`. For long tasks it also needs a long context, of some 128,000 tokens. Your administrator can tell you [which one](../administrators/language-models.md#choose-one).

## What will work

It depends on **what the application does** and on **which models your platform has**. To know what you can do in yours, **[write your key in its start page](start.md#what-you-can-do-with-your-key)**. It shows each thing, if it is done at once, and with which models.

This is what the applications usually need:

| The application wants to | Your platform needs |
|---|---|
| Chat, or write text and code | A model of the type `chat` |
| Look at images | One of `chat` that sees images |
| Do things by itself, such as changing files | One of `chat` that can use tools |
| Search in your documents by their meaning | One of the type `embedding` |
| Write what you say | One of the type `transcription` |
| Read aloud | One of the type `speech`, that works at once |
| Draw an image | One of the type `image`, that works at once |

**The API of OpenAI is large, and queve-nano has a part of it.** An application that only uses the *Responses API*, the *Realtime API* or the *Assistants API* of OpenAI will not work. If it has an option such as *Use Responses API*, turn it off.

## If it does not work

| What you see | What to do |
|---|---|
| 401, or *invalid key* | Copy the key again, and check that it has not expired |
| 404, or *not found* | Check that the address ends in `/api/openai/v1`, without another slash. If it is right, the application uses a part of the API of OpenAI that is not here |
| 400, with the name of the model | Write the name exactly as [the start page](start.md#what-you-can-do-with-your-key) shows it |
| 422, or *budget has been exceeded* | The budget is exhausted: [see when it is renewed](projects.md) |
| 503, *Model is blocked* | The machine of that model is off or paused. Use another model, or try later |
