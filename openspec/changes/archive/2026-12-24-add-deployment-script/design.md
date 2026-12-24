# Design

- **The script only calls Docker Compose and `nano init`.** The logic that needs tests, such as
  the options and the secrets, stays in Python.
- **The image has the Compose file and the script.** Downloading them from GitHub would need
  another address for `edge`, and the versions could be different. An upgrade replaces the
  script while it runs, so it is written in another file and renamed.
- **The chat is a profile of Compose**, in `COMPOSE_PROFILES`. Two Compose files would have to be
  tested in each release. Compose does not stop a service whose profile is no longer chosen, so
  `start` does it.
- **Removing the chat keeps the conversations.** Deleting them cannot be undone, so it is a
  separate command in the guide.
- **0.2.0 always had the chat** and did not say it in `.env`: the upgrade adds it.
- Backups are not in the script yet: OPS-01.
