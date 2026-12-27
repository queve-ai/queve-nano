# Releases

Merging to `main` publishes the `queveai/queve-nano:edge` image on Docker Hub,
unless only documentation changed. release-please keeps a pull request open with
the next version and its changelog; merging it creates the tag, the GitHub release
and the `:X.Y.Z` and `:latest` images, and adds to the release the script `queve-nano` and the
link to its documentation.

Before merging a release pull request:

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
   sentences on what people can do now that they could not do before. Then write the version in
   `PREVIOUS`, in `tests/integration/test_upgrade.py`, and remove what only served the one before.

The release pull request is opened by GitHub Actions, so its CI run waits until a
maintainer approves it ("Approve workflows to run"). Approve it only when you are
about to release, because every merge updates the pull request.

[override]: https://github.com/googleapis/release-please#how-can-i-fix-release-notes
