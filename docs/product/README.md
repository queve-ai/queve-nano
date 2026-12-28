# Documentation of queve-nano

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

**Not every platform has the same.** Whoever installs it chooses its layers, one on top of the other:

| Layer | What people have |
|---|---|
| **Models** | Only the API, with a key that the administrator gives them |
| **Web** | Also a page where they enter with the account of the organization, see their projects and create their keys |
| **Chat** | Also a chat in the browser |

The batches, the machines of other people and the monitoring are optional too. Each page says what it needs, and
[Choose the layers](administrators/install.md#choose-the-layers) compares them.

Choose what you do with the platform:

| You | Your guide |
|---|---|
| **Use it**: you chat, use the API from your programs, or take part in a project | [For users](users/README.md) |
| **Run it**: you install it, and look after its models, people, projects and nodes | [For administrators](administrators/README.md) |
| **Lend a machine to it**: somebody has asked you to run a command on a computer with a GPU | [For owners of a node](node-owners/README.md) |

To try it on your computer, start with the [first steps](administrators/first-steps.md).

queve-nano adds as little code of its own as possible. See [what each feature costs, and what you lose
without it](../development/own-code.md). To develop it, see the
[development documentation](../development/README.md).
