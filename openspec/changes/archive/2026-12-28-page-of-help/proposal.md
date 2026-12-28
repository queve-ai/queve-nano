# A page that says what a user has

## Why

What a user can do depends on the edition. The guide asked them to open the address and to deduce it: the chat, their projects, or an error 404. In *Models API*,
whoever had a key found an error, and could not know if the address was right, if the key worked or whom to ask.

## What Changes

- A page, `/help`, that is the same file in all the editions. Caddy fills in what each one has. In *Models API* it is also the first page.
- It checks a key in the browser with `GET /api/v1/key` and `GET /v1/models`, that already existed. The first one now also says the project.
- `CONTACT`, in `.env`: an email or an address to ask for help.
- It is in English and in Spanish, as the page of the projects.

Discarded: a page with a sign-in, which *Models API* does not have; and saying it only in the guide, because it does not know what each organization has installed.

**What it shows to anybody**: that there is a queve-nano, its edition and the contact. The first pages of the other editions already show the first two.

## Impact

The entry, with two more files, and a field more in the credit of a key.
