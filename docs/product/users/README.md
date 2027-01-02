# For users

This guide is for you if your organization has this platform, and you want to use its AI models. If you have to install it or look after it, go to [the guide for administrators](../administrators/README.md).

**[Start here](start.md)**: a page of your platform says what you can do with it.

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

If you do not know which one you have, [look at its start page](start.md).

### With the Models API edition

You use the models **from a program**: one that you write, or a tool that lets you choose the address of its AI service, such as a code editor. There is no page where you sign in. The
administrator creates your project, decides its budget, and gives you a key.

With that key, you can:

- [Use an application that already exists](use-in-apps.md), such as a code editor. You do not have to program.
- [Write your own program](../developers/README.md). It has its own guide, for developers.
- [Know how much you can still spend](../developers/api.md#budget).

What you can ask for [depends on the models](../developers/api.md#what-there-is) that your administrator has chosen.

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

If the administrator has installed them, each project also has more [AI services](ai-services.md): experts that answer from documents, notebooks to study, transcription, images and others.

## Lend your GPU

If you have a computer with Linux and a GPU, you can [share it with the other users](lend-your-gpu.md), with any of the three editions. You agree on it with the administrator, your own programs go first, and
you can leave when you want.

## What is kept about you

- The conversations of the chat, if there is one, until you delete them.
- The files of the [batches](../developers/batches.md), until 7 days after they end, and the files that you upload
  for them, 14 days. The administrator can change it.
- How much you have spent, and with which model. **Not what you ask or generate.**

If the model runs on the machine of somebody else, its owner could read the requests that arrive there.
The administrator decides which machines are used.
