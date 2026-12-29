# Use it from an application

Many applications with AI let you choose where their models are. If one of them can use **an API compatible with OpenAI's**, it can use the models of your platform, and you do not have to
program: a code editor, a chat on your computer, or a tool that automates tasks.

## What it asks for

| The application calls it | What to write | Where it is |
|---|---|---|
| *Base URL*, *API base*, *Endpoint* | `https://ai.example.org/v1` | The address of your platform, with `/v1` at the end |
| *API key* | `sk-...` | [Create one for this application](projects.md#create-a-key) or, if your platform [does not have that page](README.md#what-you-can-do), ask the administrator for it |
| *Model*, *Model ID* | A name such as `llm-chat` | In [the start page](start.md#what-you-can-do-with-your-key) of your platform: write your key there, and it shows the models that you can use |

If the application has a list of providers, choose *OpenAI Compatible*, or a similar name. With the one that is only called *OpenAI*, some do not let you change the address.

## Where to write it

This is what their own guides said in December 2026. We have not tried these applications with queve-nano:

| Application | What it is | Where |
|---|---|---|
| [Open WebUI](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible) | A web chat | *Admin Settings → Connections → OpenAI → Add Connection* |
| [Cline](https://docs.cline.bot/provider-config/openai-compatible) | An assistant that writes code in Visual Studio Code | In its settings, *API Provider: OpenAI Compatible* |
| [Zed](https://zed.dev/docs/ai/use-api-access) | A code editor | In the settings of its AI providers, one compatible with OpenAI |
| [n8n](https://docs.n8n.io/integrations/builtin/credentials/openai/) | It automates tasks | In the credential of OpenAI, *Base URL* |

For another one, look in its guide for *OpenAI compatible* or *custom base URL*.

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
| 404, or *not found* | Check that the address ends in `/v1`, without another slash. If it is right, the application uses a part of the API of OpenAI that is not here |
| 400, with the name of the model | Write the name exactly as [the start page](start.md#what-you-can-do-with-your-key) shows it |
| 422, or *budget has been exceeded* | The budget is exhausted: [see when it is renewed](projects.md) |
| 403, *Model is blocked* | The machine of that model is off or paused. Use another model, or try later |
