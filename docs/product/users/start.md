# Start here

Your platform has a page that says **what you can do with it**. Open `/start` in its address, for example `https://ai.example.org/start`. You do not have to sign in. If you do not know the address, ask your administrator.

## What your platform has

The first thing that it says is the edition that your organization has installed, and what you can do with it:

![The start page of the AI services edition, with the chat, the projects and the key](../images/start.png)

| If it is | Go first to |
|---|---|
| **AI services** | [The web chat](chat.md), to talk with the models. For everything else, your projects |
| **Web admin** | [Your projects](projects.md), to see your budget and create a key |
| **Models API** | There are no projects to manage: the administrator gives you a key. Try it in the same page |

At the end, it says whom to ask if you need help.

## What you can do with your key

Not all the platforms can do the same things: **it depends on the models that your administrator has chosen**. Write a key in the page to see what it is for:

![A key that works, with its project, its credits and a table of what it can do](../images/start-key.png)

- **The name between parentheses**, such as `embedding`, is the one that the API and the guides use for that type of model. `vision` and `tools` are two things that some models of the type `chat` can also do.
- **At once**: the answer comes while you wait. It is what the applications need.
- **In a batch**: you send [a file with the requests](../developers/batches.md) and collect the answers later. It costs less.
- **With a ❌ in both**, there is no model for that in your platform, or your project cannot use it. If you need it, ask the administrator.

The key is only sent to your platform, and the page does not store it.

## Next steps

In the order of this guide. The first two are only for the editions that have them:

1. [Talk with the models in the web chat](chat.md), without programming. It is in the AI services edition.
2. [See your projects and create a key](projects.md). It is in the AI services and Web admin editions.
3. [Use the models from an application](use-in-apps.md) that already exists, without programming.
4. [Write a program](../developers/README.md) that uses the models. It is in the guide for developers.
