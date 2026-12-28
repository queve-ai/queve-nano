# One command to install

## Why

Installing needed three commands: download the script, make it executable and run it. Most projects that people install on their
own machine give one, that is copied and pasted. Besides, a trial did not ask for the edition, although it is the first thing that the
documentation explains, and said how to sign in before the long messages of the first start, where nobody saw it.

## What Changes

- `install.sh`, in the root of the repository, downloads the script of the latest version in the directory `queve-nano`, and
  runs its `install` with the same options. The questions are answered in the terminal, although the input is the script.
- A trial also asks for the edition.
- The installation ends with how to enter: the person and the password, or the administration if there are no people.
- The pages of the documentation only have the notice of development if they have changed after the last release, and the
  pull request of a release removes them. Before, the documentation of a published version also had it.
- The command also installs a given version, with `QUEVE_NANO_VERSION`, because the documentation of each release has to install
  that one.

Discarded:

- **That the script `queve-nano` installs itself when it is read from the input.** It would be one file less, but it would have two ways of
  working, and it would not serve for the versions that are already published.
- **Publishing `install.sh` with each release.** It always downloads the latest one, so the one of `main` serves for all.

The three commands are still in the guide, for whoever wants to read the script first, or to install a given version.

## Impact

A new file, the script, its guides, and the README, which is also ordered by editions.
