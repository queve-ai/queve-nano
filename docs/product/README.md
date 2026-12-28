# Documentation of queve-nano

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

**Not every platform has the same.** Whoever installs it chooses one of three editions, and each one has what the previous one
has:

| Edition | What people have |
|---|---|
| **Models API** | Only the API, with a key that the administrator gives them |
| **Web admin** | Also a page where they enter with the account of the organization, see their projects and create their keys |
| **AI services** | Also a chat in the browser, and other services later |

Each edition has optional modules, such as the batches, the machines of other people, the monitoring or the chat. Each page says what it needs, and
[The editions](administrators/editions.md) compares them.

Choose what you do with the platform:

| You | Your guide |
|---|---|
| **Use it**: you chat, use the API from your programs, or take part in a project | [For users](users/README.md) |
| **Run it**: you install it, and look after its models, people, projects and nodes | [For administrators](administrators/README.md) |
| **Lend a machine to it**: somebody has asked you to run a command on a computer with a GPU | [For owners of a node](node-owners/README.md) |

To try it on your computer, follow the [first steps](administrators/first-steps.md).

queve-nano adds as little code of its own as possible. See [what each feature costs, and what you lose
without it](../development/own-code.md). To develop it, see the
[development documentation](../development/README.md).
