# Releases

Merging to `main` publishes the `queveai/queve-nano:edge` image on Docker Hub,
unless only documentation changed. release-please keeps a pull request open with
the next version and its changelog; merging it creates the tag, the GitHub release
and the `:X.Y.Z` and `:latest` images, and adds to the release the script `queve-nano` and the
link to its documentation.

## Two branches

| Branch | What it receives | What it publishes | Who decides |
|---|---|---|---|
| `main` | Everything | 0.8.0, with what is new | The maintainer |
| `0.7.x` | Fixes, and patch versions of the dependencies | 0.7.1, 0.7.2... | Nobody: the workflow *Patches* publishes it on Wednesdays, if its CI is green |

Publishing 0.7.0 creates `0.7.x` from it. When 0.8.0 is published, its own branch takes the place of `0.7.x`, which
receives nothing more: delete it.

- **A fix is made in `main` first.** If it is also for who has the last release, take it to its branch, with another
  pull request: `git cherry-pick -x <commit>`. Nothing new goes there.
- **Renovate opens its pull requests in both.** The patch versions also go to `main`: if not, 0.8.0 would have older
  ones than 0.7.x.
- For an urgent patch, start the workflow *Patches* by hand.
- The rules of `main` in GitHub have to include the branches `*.x`: without them, something could be merged before its
  checks end.
- If `main` only has fixes, its pull request proposes a version such as 0.7.1. It is not published: that number is for the
  branch.

The notices of the documentation, that say that a page may describe what is not released yet, are only in the pages that have
changed after the last release. Each time that release-please updates its pull request, the workflow *CD* removes them there.

## Publish a version with something new

Before merging its pull request:

1. Follow `docs/product/administrators/first-steps.md` and the installation as they are written,
   with `QUEVE_NANO_VERSION=edge` and the script of `main`. Update the features of the README only if a main one
   is new. release-please changes the version in its link to the documentation.
2. If a page has changed for people, take again its image in `docs/product/images`: in English, with the
   people of `example.org`, and without real keys.
3. Read the generated notes. A change that needs an action to upgrade must be under
   *BREAKING CHANGES*. If it is missing, edit the description of its merged pull
   request with a [`BEGIN_COMMIT_OVERRIDE`][override] block. If the image or the configuration of Caddy, the
   databases, the tunnel or the engines has changed, say it in the summary of the release: they stop for some seconds.
4. After publishing, start the summary of the GitHub release with one or two
   sentences on what people can do now that they could not do before. Then write in `OLDEST`, in
   `tests/integration/test_upgrade.py`, the first version of the minor one before the next, and remove what only
   served older ones. The test already finds the last one by itself.

The release pull request is opened by GitHub Actions, so its CI run waits until a
maintainer approves it ("Approve workflows to run"). Approve it only when you are
about to release, because every merge updates the pull request.

[override]: https://github.com/googleapis/release-please#how-can-i-fix-release-notes
