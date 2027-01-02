# AI services in each project

## Why

A chat answers questions. A teacher, an office or a research group also wants an assistant that answers from their documents, a notebook of sources, many documents summarized at once, images and sound. These services already existed in another platform, with their tests and a year of use.

## What Changes

The edition *AI services* can install experts, notebooks, batches of documents, a chat for each project with skills and MCP servers, images, speech, transcription, music and video. Each group is an option, and none is installed if nobody chooses it.

- **Their code comes as it was, in `ai-services/`**, with its SDK, its tests and its example services. What changes is the connection with the platform, and the language: the code is in English, and the interface in English and Spanish.
- **They do not depend on queve-nano.** They need an API compatible with the one of OpenAI. Here they are joined to the accounts, the projects, the keys and the databases of the platform, from `editions/ai-services/services/`.
- **Each project of the portal has the tab *AI services***, and the services have links back to the portal.
- Users sign in once. Whoever cannot have keys in a project can also use its services.
- The consumers of a project use its shared experts and notebooks. The rest, only if an owner allows it.
- Their keys only use the types of model that an owner chooses, apart from the services.
- The owners and the editors of a project see what the others make: documents, images, audio and video.
- An administrator can open a project, so that people join it by themselves as consumers, with the same rules as the applications.
- `./queve-nano backup` and `upgrade` also copy the files of the services.

## Decisions

- **Moved, and not written again.** A first version was written for this platform, with the same functions. It was discarded: it lost the tests and the details of an interface that people already used.
- **The same databases.** The services keep their data in the PostgreSQL of DocumentDB, which already has `pgvector`, and the chat of the projects in FerretDB. Another database would be two more containers, and two more copies.
- **A frame of their own, and not the portal.** The services can then be used without the portal, and the portal does not know their pages.
- **A second LibreChat for the projects.** The personal chat has no projects, and this one needs changes in its image for the skills and the documents. Each one is installed without the other.
- **The instructions of the models stay in Spanish**, as they were measured. The answers are in the language of the question. The short example services are in English.
- **The marks of generated content are not installed**: they need a certificate.

## Discarded

- **An installer of only the AI services.** They can be started without the platform, for development.
- **MongoDB**, except when the services are used without queve-nano and choose it.
