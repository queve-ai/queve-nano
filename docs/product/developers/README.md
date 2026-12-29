# For developers

This guide is for you if you write programs, and want them to use the AI models of the platform. If you only want to use an application that already exists, go to [the guide for users](../users/README.md).

## What you can do

| To | What you need | Go to |
|---|---|---|
| **Use the models in your program**, with the same API as OpenAI | [A key](../users/projects.md#create-a-key) | [The API](api.md) or, in Python, [the library of OpenAI](python.md) |
| **Send many requests that can wait**, for less | A key | [Batches](batches.md) |
| **Let each user of your application spend their own budget**, and not one of the application | An administrator has to register your application | [Each user spends their own budget](user-budgets.md) |
| **Write that application** without real users nor an administrator | Linux, Docker and a key | [Develop on your computer](on-your-computer.md) |

## Which one is yours

- **A program only for you or for your project**, such as a script that summarizes documents: a key of that project.
- **An application for many people**, such as a web page: let each user spend their own budget, with their limits and their projects. They sign in with the account of their organization, so you do not have to manage accounts or passwords either. It is what makes your application a part of the platform.

## More than the API of OpenAI

The API works with what is written for OpenAI. The platform also has some things that OpenAI does not:

- **[What each model is for](api.md#models)**, what it costs, and what it can do. Your application can choose one, or show them to its users.
- **[What is left of the budget](api.md#budget)**, to warn before it is exhausted.
- **[The projects of each user](user-budgets.md#see-their-projects)**, to share work with the people of a project.
- **[Order what a search finds](api.md#rerank)**, for a better search.

What you can use [depends on the models](api.md#what-there-is) that the administrator has chosen.
