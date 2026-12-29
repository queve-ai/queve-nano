# For developers

Developers write programs that use the models of the platform: this guide is for them, and here *you* are one. If you only want to use an application that already exists, go to [the guide for users](../users/README.md).

## What you can do

| To | What you need | Go to |
|---|---|---|
| **Use the models in your program**, with the same API as OpenAI | [A key](../users/projects.md#create-a-key) | [The API](api.md) or, in Python, [the library of OpenAI](python.md) |
| **Send many requests that can wait**, for less | A key | [Batches](batches.md) |
| **Let the users of your application sign in** with the account of their organization, and pay with their own budget | An administrator has to register your application | [Let your users sign in](sign-in.md) |

## Which one is yours

- **A program only for you or for your project**, such as a script that summarizes documents: a key of that project.
- **An application for many people**, such as a web page: let your users sign in. Each one spends their own budget, with their limits and their projects, and you do not have to manage accounts or passwords. It is what makes your application a part of the platform.

## More than the API of OpenAI

The API works with what is written for OpenAI. The platform also has some things that OpenAI does not:

- **[What each model is for](api.md#see-which-models-you-have)**, what it costs, and what it can do. Your application can choose one, or show them to its users.
- **[What is left of the budget](api.md#what-is-left)**, to warn before it is exhausted.
- **[The projects of each user](sign-in.md#see-their-projects)**, to share work with the people of a project.
- **[Order what a search finds](api.md#order-what-a-search-finds)**, for a better search.

What you can use [depends on the models](api.md#what-you-can-do) that the administrator has chosen.
