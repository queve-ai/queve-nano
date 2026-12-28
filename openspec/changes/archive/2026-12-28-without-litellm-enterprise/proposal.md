# LiteLLM without its package that is not open source

## Why

Everything in the platform has to be open source (NFR-02). LiteLLM is, with the licence MIT, but its official image also has the package `litellm-enterprise`, that can only be used in
production with a subscription. We do not use what it does, but LiteLLM loads it by itself when it finds it.

Issue: #234.

## What Changes

- The gateway has a file `litellm_enterprise.py`, of one line, that raises `ImportError`. Python finds it before the package, because it is in `PYTHONPATH`. LiteLLM already expects that
  the package may be missing, and goes on. The copy that is inside `litellm/enterprise` needs the package, so it is not loaded either.
- A test checks in the running gateway that neither can be loaded, for when a new version changes something.

**What is lost**, measured in 1.115.1: 14 of its 759 addresses, about the audit, the settings of its emails, and its own *Projects*, which are not the ones of queve-nano. Nothing used them.

Of the other 212 Python packages of the image, and the 50 of its second environment, which is not used, none has a commercial licence. The other images of the platform are of open-source
projects.

## Discarded

- **An image of ours without the package.** It is cleaner, because the file is not even in the disk, but it has to be built, published and updated with each version. It can be done later
  if somebody needs it.
- **Installing `litellm` from PyPI in an image of ours.** Its extra `proxy` also installs the package, and we would have to repeat what the official image prepares.
- **Hiding the directory of the package with an empty one.** Its path has the version of Python, so it would stop working without any error.

## Impact

The package is still in the image that each installation downloads from its authors, without being used. The gateway starts again in the upgrade.
