# For users

Users are the people who use the models of the platform: this guide is for them, and here *you* are one. Who installs it and manages it
is an [administrator](../administrators/README.md), of your organization.

## Start here

What you can do depends on what your organization has installed. **Open `/help` in the address of the platform**, for example `https://ai.example.org/help`. It says
which edition is installed and what it includes, how to start, and who can help you:

![The page of help, with the edition, how to start and the result of checking a key](../images/help.png)

If you already have a key, write it there to see if it works, how much is left and which models you can use. If the page does not open, ask your administrator for the
address.

## Three ideas

They are the same in all the platforms:

<div class="grid cards three" markdown="1">

- 📁 **Project**

    Everything that you spend comes from a project. It can be only yours, or shared with more people. You choose the project, or the administrator does.

- 🪙 **Credits**

    They are the unit of the budgets. Each model has its price, and what a request costs depends on how long the question and the answer are.

- 🔑 **Key**

    It is the password of a program. It belongs to one project, that pays for what the program does. The chat does not need one.

</div>

## What you can do

queve-nano gives you AI models that run on the machines that your organization has chosen. It has three editions, and your organization has installed one of them. They are like
layers: **each edition has its own layer and all the ones below it**, so you can do more or fewer things depending on which one you have.

<div class="editions" markdown="1">

💬 **[AI services edition](#with-the-ai-services-edition)**
You talk with the models in a web chat, without programming

📊 **[Web admin edition](#with-the-web-admin-edition)**
You manage your projects and your keys in a web page

🔌 **[Models API edition](#with-the-models-api-edition)**
You use the models from your programs, with a key

</div>

If you do not know which one you have, [open `/help`](#start-here).

### With the Models API edition

You use the models **from a program**: one that you write, or a tool that lets you choose the address of its AI service, such as a code editor. There is no page where you sign in. The
administrator creates your project, decides its budget, and gives you a key.

With that key, you can:

- [Ask the models](api.md), with the same API as OpenAI, so most programs only need another address and another key.
- [Send many requests at once](api.md#batches), and collect the answers later. It is also how you make images, audio and video.
- [Know how much you can still spend](api.md#what-is-left).

### With the Web admin edition

You still use the models from a program, but **you manage your projects and your keys yourself**, in a web page. You sign in with the account of your organization, and do not have to
ask the administrator for each key.

In that page, you can also:

- [See your projects and what is left of their budget](projects.md). You have a personal one, and you can be in others that you share with more people.
- [Create and revoke keys](projects.md#create-a-key), as many as you need: for example, one for each program.
- [Add users to a project](manage-a-project.md), if you are its owner, and limit how much each one can spend.

### With the AI services edition

You can also use the models **without programming**, in a [web chat](chat.md): you sign in with the same account, choose a model and write. It does not need a key, and what you ask is
paid by your personal project.

## Lend your GPU

If you have a computer with a GPU, you can [share it with the other users](lend-your-gpu.md), with any of the three editions. You agree on it with the administrator, your own programs go first, and
you can leave when you want.

## What is kept about you

- The conversations of the chat, if there is one, until you delete them.
- The files of the [batches](api.md#batches), until 7 days after they end, and the files that you upload
  for them, 14 days. The administrator can change it.
- How much you have spent, and with which model. **Not what you ask or generate.**

If the model runs on the machine of somebody else, its owner could read the requests that arrive there.
The administrator decides which machines are used.
