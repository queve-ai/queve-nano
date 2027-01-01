# The chat of a project

Each project has its own chat, to talk with a model and give it documents. It is one of the [AI services](ai-services.md): open a project, the tab *AI services*, and *Generic chat*.

The first time in each project, you have to accept the terms of use.

## It is not your personal chat

Your platform also has [the web chat](chat.md), at its main address. They look the same, but your conversations are not shared between them:

| | The web chat | The chat of a project |
|---|---|---|
| **Who pays** | Always your personal project | The project that you opened |
| **Files and images** | ❌ | ✅ |
| **Skills and MCP servers** | ❌ | ✅ The ones of the project |
| **Your conversations** | Until you delete them | Until you delete them, or 90 days without using them |

In both, **nobody else of the project sees your conversations**. The *Projects* at the left of the chat are only folders for them.

Neither of them searches on the web, has voice, or can be used from a program: for that, [use the models from an application](use-in-apps.md).

## Choose the model

At the top. *Chat* is the one that your administrator has chosen, and is right for almost everything. There can also be *Chat with the reasoning model*, slower, for difficult questions. Below them are the other models of the project, by their name.

## Attach a document

Press *+*, in the box, and *Short document (read whole)*. You can also drag the file. The model receives **all the text** of the document, so you can ask for a summary or a review.

It has to fit in what the model can read at once, together with the conversation. If it does not:

- start a new conversation, or attach only a part of it;
- put it in [a notebook](notebooks.md), that searches in long documents and cites them.

**This chat does not search in long documents, and its answers do not open the document at the passage.** The [experts](experts.md) and the [notebooks](notebooks.md) do.

### How it is read

If your platform also has [Documents](documents.md), a window asks how to read each PDF, Word, PowerPoint, Excel or HTML file:

| | What the model receives | When |
|---|---|---|
| *Quick reading* | Only the text, at once. The figures are lost, and the formulas of a PDF are usually wrong | A document with only text |
| *Full reading* | Also the tables, the formulas of a PDF, and a description of each figure. It takes minutes | Scanned pages, formulas or figures that matter |

- The window says if the document fits, and how long it takes. Of a PDF, you can choose the pages.
- *Review before attaching it* shows what is doubtful next to the original, and you can correct it.
- What was read is kept 30 days in *My documents*. If you attach it again, you can use that version at once.
- If you close the chat before it ends, it is not attached, but you have it in *My documents*.

Without that service there is no window, and the reading is always the quick one.

## Attach an image

Press *+* and *Image*, or paste it. The model has to be one that sees images.

## Skills

A skill is a procedure for a task, such as correcting an exercise with the criteria of a course: which steps to follow, and how to answer.

**To use one, write `$` at the start of the box** and choose it from the list. Then write your message, or attach what it has to work with. In *Skills*, in the tab *AI services*, you see all the ones of the project, and *Use in the chat* opens the chat with one of them ready.

The chat can also use a skill by itself, if what you ask fits it.

### Create one

The owners and the editors do it, in *Skills*, with *New skill*:

- **The description** says what it is for, when to use it, and when not. The model reads it to decide.
- **The instructions** are the steps, the criteria and the format of the answer.

It reaches the chat in some minutes. In the same page you choose which skills of the platform the project offers.

## MCP servers

They are external services that the chat can ask, such as the catalogue of a library. To use one in a conversation, press *+*, *MCP Servers*, and turn it on.

**What you write in that conversation can reach that service.** Do not turn it on if you work with private data.

The owners and the editors add them, in *MCP servers*, with their address and, if they need it, a key that all the project shares. Only the domains that your administrator allows are accepted. If there are none, no server can be added.
