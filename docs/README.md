# queve-nano

**A local AI platform, to share your GPUs among many users.**

A university, a research centre or a company has some graphics cards, and many people who want to use AI models with them.
queve-nano joins both: it runs the models on your machines, and shares them among everybody.

- **A fair share.** Each user and each project has a budget that is renewed, so nobody takes all the GPUs, and you know who uses them.
- **All your GPUs in one place.** The ones of the server, and the ones of other machines that their owners lend, also only for some hours.
- **Under your control.** You choose the models and where they run. It is made of open-source components.

## Three editions

Choose how much you want to offer to your users. Each edition has everything that the previous one has, and you can change it
later.

1. **Models API.** Users use the models from their programs, through an API that is compatible with OpenAI's. Administrators
   give them the keys.
2. **Web admin.** It adds a web console. Users sign in with the account of their organization, create their own keys and
   manage their projects, without asking an administrator.
3. **AI services.** It adds a chat that anybody can use in the browser, without technical knowledge. If you want, also
   [more services](product/users/ai-services.md): experts that answer from documents, notebooks to study, transcription, images
   and others.

[Compare the editions](product/administrators/editions.md).

![The console of a user, with a personal project and two shared ones](product/images/projects.png)

## Why nano?

Because it is a complete local AI platform with **as little code of its own as possible**. Open-source components do most of the work,
and some 7,000 lines join them, without complex abstractions. It is small and simple on purpose: an administrator can read that
code, hack it, adapt it to their organization, or make a fork.
[What each feature costs in code, and why](development/code-overview.md) explains it piece by piece.

There is also a more complete version, with other goals, that will be published in the future.

## Where to start

<div class="grid cards" markdown>

- **[Try it](product/administrators/first-steps.md)**

    ---

    On your own computer, in some minutes and without a GPU, with example users and projects.

- **[Use it](product/users/README.md)**

    ---

    Your organization already has it, and you want to chat, use it from an application, take part in a project or lend your GPU.

- **[Program with it](product/developers/README.md)**

    ---

    Use the models from your program, or let each user of your application spend their own budget.

- **[Administer it](product/administrators/README.md)**

    ---

    Install it for real use, and look after its models, users and projects.

</div>

queve-nano is open source, and you can also [take part in its development](development/README.md).
