# Manage a project

**The Web admin edition and the AI services edition have this**, in the [page of the projects](projects.md). With the Models API edition, the administrator does it.

If you are an owner of a project, you decide who is in it and what each one can do. An administrator creates it, and says who its
first owners are.

Open the project in `/portal`, and the tab *People*:

![The people of a project, with the role, what each one has spent and their limits](../images/members.png)

## The three roles

| | Owner | Editor | Consumer |
|---|---|---|---|
| Add and remove people, choose their roles and their limits | ✅ | ❌ | ❌ |
| Delete the project | ✅ | ❌ | ❌ |
| Create keys, to use the models from their programs | ✅ | ✅ | Only if you allow it |

- **Owners and editors are the team**, such as the teachers of a course or the people of a laboratory.
- **Consumers** only use what the project offers, such as the students of the course. They can be thousands.
- Several people can be owners. A project always has one: the last one cannot leave, nor have another role.

## Add people

Write their emails, one per line or separated by commas, and choose their role. Use the email of the account with which they
sign in.

- Whoever has signed in before joins at once.
- The rest stay invited for 30 days, and join the first time they sign in. Until then you can cancel
  the invitation.

The platform does not send emails: tell them the address.

An administrator can also [open a project](../administrators/projects.md#let-people-join-by-themselves), for example to everybody with an email of your organization. They join by themselves, as consumers.

To change the role of somebody, press *Change* next to them.

## What each one spends, and its limit

You see what each person has spent this week, but not what they ask or generate. It can take a minute
to appear.

Without limits, anybody can spend all that is left of the project, and then it stops for everybody until Monday. To avoid it:

- **For all the consumers at once**, write a weekly limit in *For all the consumers*. It is for each one of them, and also for the ones that you add later.
- **For one person**, with any role, press *Change* next to them and write theirs. For a consumer, it takes the place of the one of all.

The limit counts all that the person spends in this project, with any key. The spend is counted after each answer, so a few requests can pass it.

## Keys for the consumers

The consumers cannot create keys, unless you turn it on in *For all the consumers*. It is useful, for example, in a programming course.

If you turn it off, the keys that they had in this project are deleted at once.

## What the consumers can use

If the platform has [AI services](ai-services.md), the consumers only use what somebody of the team has shared with the project: its experts and its notebooks. That is enough, for example, for the students of a course.

To let them use more, turn it on in *For all the consumers*: the chat of the project, *Documents*, images, speech and the others. What is off, they neither see nor can use, also from a program.

- It counts from that moment, also when you turn it off.
- In their personal project they have all the services, with their own credits. If you close an expert during an exam, they still have that chat.

## Remove somebody

Press *Change* next to them, and remove them. Their keys of the project are deleted at once, and
it cannot be undone: if they come back, they need new ones. Their personal project and the others do
not change.

Whoever is disabled in the organization loses all their keys without anybody acting.

## Delete the project

At the end of *People*, press *Delete it…* and write its name. The keys of everybody in it stop working at once, and also the applications and the batches that use it. **It cannot be undone.** What was spent stays in the platform, for the administrators.

## What you have to ask an administrator for

Another budget or other models.
