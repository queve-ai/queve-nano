# AI services

## Purpose

Experts, notebooks, documents, a chat, images and sound for each project.

## Requirements

### Requirement: Optional services

Each group of AI services SHALL be an option of the installation, and MUST NOT be installed by default.

#### Scenario: Only one group

- **WHEN** an administrator installs only the documents
- **THEN** the chat of the projects and the audiovisual services do not run, and nobody sees them

#### Scenario: A wrong combination

- **WHEN** the options chosen cannot work together
- **THEN** the installation says which one is missing, before it changes anything

### Requirement: The services of a project

Each project SHALL lead to its AI services, and what is used there SHALL be paid by that project with the limits of the person.

#### Scenario: From the portal

- **WHEN** a person opens the tab of the services in a project
- **THEN** they enter without signing in again, in that project

#### Scenario: A consumer without keys

- **WHEN** a consumer who cannot have keys opens them
- **THEN** they can use the services, and never see a key

### Requirement: What the consumers use

A consumer SHALL only use the experts and the notebooks that are shared with the project, and the services that an owner of it chooses for its consumers. The rest MUST NOT be shown to them, and MUST be rejected also by its address and by the API.

#### Scenario: Nothing chosen

- **WHEN** the owners of a project have not chosen anything
- **THEN** its consumers use its shared experts and notebooks, and neither the chat nor any other service

#### Scenario: An owner changes it

- **WHEN** an owner stops allowing a service
- **THEN** its consumers cannot use it from that moment

#### Scenario: Who creates

- **WHEN** a consumer tries to create or change an expert, a notebook, a skill or an MCP server of the project
- **THEN** it is rejected

### Requirement: Independent of the platform

The code of the services SHALL work without the other parts of queve-nano, with any API compatible with the one of OpenAI.

#### Scenario: Only an API

- **WHEN** the services are started with the address and the key of an API
- **THEN** one user can use them without Keycloak, LiteLLM or the portal

### Requirement: The databases of the platform

With queve-nano, the services SHALL keep their data in the databases of the platform, and their files SHALL be in its copies.

#### Scenario: Go back to a copy

- **WHEN** an administrator restores a copy
- **THEN** the experts, the conversations and the files are the ones of that moment

### Requirement: Quizzes for a virtual campus

The quiz of a notebook SHALL be downloadable in GIFT, which Moodle imports, with all its questions, its right answers and its explanations. The platform MUST write it from the quiz, without asking a model.

#### Scenario: Text with the marks of the format

- **WHEN** a question or an answer has characters that GIFT reserves
- **THEN** Moodle shows the same text, and the same answer is the right one

### Requirement: What a team makes

In a shared project, its owners and editors SHALL see the images, the audio, the videos and the batches of documents that the others make in the services, and correct the documents. What a consumer makes, and what anybody attaches in a chat, MUST be seen only by that person.

#### Scenario: Another editor corrects a document

- **WHEN** an editor converts a batch of documents and another one opens it
- **THEN** the second one sees it and can correct it

#### Scenario: A document attached in the chat

- **WHEN** an owner attaches a document in their chat
- **THEN** it is neither in the documents nor in the jobs of the team

#### Scenario: Somebody who stops being an editor

- **WHEN** an editor becomes a consumer
- **THEN** they no longer see what the team makes

### Requirement: Services without a model

Each service SHALL say how it is by the models that it needs and that answer now, without anybody restarting anything. A model can be available, stopped (installed, and no machine has it now) or not installed.

#### Scenario: What can wait

- **WHEN** no machine has the model of a service whose work can wait, such as the images, and a person orders something
- **THEN** it is accepted, the page says that it waits for a GPU, and it is done when there is one

#### Scenario: What answers at once

- **WHEN** no machine has the model of the chat
- **THEN** the chat and the experts can be opened, with a warning that they do not answer now

#### Scenario: Without a model that it can do without

- **WHEN** the model that orders what is found is missing or stopped
- **THEN** the experts are offered, and the owners and the editors of each project see a warning of what is worse

#### Scenario: A model that is not installed

- **WHEN** the platform has no model of video
- **THEN** the video is not shown to the users, and the owners and the editors see that it exists and that there is no model for it

#### Scenario: A short stop

- **WHEN** a machine is away for less than 2 minutes
- **THEN** the pages do not say anything

### Requirement: Whose credit it is

The services SHALL say to each person first what is left of their own limit in the project, and that of the project if it is exhausted first or if they have none. When nothing is left, they MUST say whose limit has run out and when it is renewed.

#### Scenario: A consumer with a limit

- **WHEN** a consumer with a limit opens the services
- **THEN** they read what is left of theirs, and not only what the project has

#### Scenario: The limit of the person runs out

- **WHEN** a person has spent their limit and asks something
- **THEN** they read that it is theirs, when it is renewed, and that an owner of the project can give them more

#### Scenario: The project runs out

- **WHEN** the project has no credits left and the person has
- **THEN** they read that it is that of the project, for everybody, and when it is renewed

### Requirement: Conversations in any device

The conversations with the chat of a project, the experts and the notebooks SHALL be kept in the platform, encrypted those of the experts and the notebooks, and only their person can read them. Each one MUST be deleted after the days without using it that the administrator chooses, 90 if they do not.

#### Scenario: Another device

- **WHEN** a person asks an expert in one device and opens it in another one
- **THEN** they find the conversation there, with its answers and its sources

#### Scenario: Who manages the expert

- **WHEN** an owner of the project opens the expert
- **THEN** they do not see what the others have asked

#### Scenario: Without using it

- **WHEN** a conversation has not been used in the days that the administrator has chosen
- **THEN** it is deleted

#### Scenario: Who is not in the project

- **WHEN** somebody uses a public expert without being in its project
- **THEN** their conversation is only in their browser, and the page says so

### Requirement: Experts without documents

An expert without published documents SHALL answer only if who manages it has turned it on, and then only with its instructions and without citing anything. Otherwise nobody MUST be able to ask it, because it may be one that is still being prepared.

#### Scenario: One that helps to write

- **WHEN** who manages an expert writes its instructions, turns on that it answers without documents, and a consumer asks it
- **THEN** it answers as its instructions say, and it shows no sources

#### Scenario: One that is being prepared

- **WHEN** an expert has no published documents and nobody has turned that on
- **THEN** the consumers do not see it

### Requirement: Scanned pages

When there is a model that sees images, it SHALL read the scanned pages of the documents of the experts and those of the full reading, and who asks for it SHALL pay for it as for any other use of a model. A page that the model cannot read MUST stay as the OCR read it, and the conversion MUST say so.

#### Scenario: Notes written by hand

- **WHEN** a person converts, with the full reading, a PDF with scanned notes that have formulas
- **THEN** the result has the text and the formulas in LaTeX, and its pages are marked to be checked

#### Scenario: No model sees images

- **WHEN** the platform has none
- **THEN** the OCR reads those pages

### Requirement: Repealed norms

An expert of norms SHALL tell who manages it which of its norms another one of them says that it repeals, with the sentence. Only a person decides it, and nobody MUST have to fill in the data of each norm.

#### Scenario: Two versions of the same one

- **WHEN** an expert has a norm and a later one that says that it repeals it
- **THEN** who manages the expert sees both, with the sentence, and can say that it is repealed or that it is in force

#### Scenario: It is repealed

- **WHEN** a person says that a norm is repealed
- **THEN** the expert no longer uses it in its answers, and it can still be opened

#### Scenario: It is in force

- **WHEN** a person says that it is in force
- **THEN** it goes on being used, and nobody is asked again about those two

### Requirement: Language of the services

The services SHALL be in English and in Spanish, and each person SHALL choose theirs.

#### Scenario: The language of the portal

- **WHEN** a person enters from the portal in one language
- **THEN** the services are in that language
