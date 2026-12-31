# nodes Specification

## Purpose

How other machines lend their engine to the platform, and stop doing it.

## Requirements

### Requirement: Join with only outgoing connections

A node SHALL join with a password of its own and only connections to the public address of the
platform. It MUST NOT need privileges, nor be able to reach the internal services.

#### Scenario: Machine without open ports

- **WHEN** the machine runs the command that the administrator was given
- **THEN** its engine and its models appear in the list of nodes

#### Scenario: More than its own port

- **WHEN** a node asks the tunnel for the port of another one, or for an internal service
- **THEN** the tunnel rejects it

### Requirement: Approved models

The models of a node SHALL NOT be usable until an administrator approves each one, with its name
and its price.

#### Scenario: Node that announces an existing model

- **WHEN** a node starts to serve a model with the name of an existing one
- **THEN** it receives no requests until an administrator approves it

#### Scenario: Two nodes with the same model

- **WHEN** an administrator approves a model with the name of an existing one
- **THEN** it has the same price, and the requests are shared among them

### Requirement: Models follow the nodes

The gateway SHALL use an approved model only while its node can serve it. The models added by hand
MUST NOT change.

#### Scenario: Node that goes away and comes back

- **WHEN** a node stops answering
- **THEN** its models receive no requests, and receive them again when it answers

### Requirement: Pause without cuts

A paused node SHALL receive no new requests, and its answers in progress SHALL end. The
administrator MUST know when the engine can be stopped.

#### Scenario: Long answer in progress

- **WHEN** an administrator pauses a node while it writes a long answer
- **THEN** the command ends when the answer has ended complete

### Requirement: Managed nodes

An administrator SHALL be able to choose the engine, its image, its options and the model of a
managed node from the platform. Its machine MUST only need one command, and only outgoing
connections, and for a GPU the tools of NVIDIA, without changing the configuration of Docker.

#### Scenario: New machine

- **WHEN** the machine runs the command and the administrator chooses an engine and a model
- **THEN** people can use the model, and nobody has done anything else on the machine

#### Scenario: Another model

- **WHEN** the administrator chooses another engine or model for the node
- **THEN** the machine downloads the new engine while the node still serves, the answers in progress end,
  and then the new one replaces it

#### Scenario: It cannot start

- **WHEN** the machine cannot start the engine
- **THEN** the administrator sees what it said

#### Scenario: Free the GPU

- **WHEN** the administrator stops the engine of the node
- **THEN** it ends its answers and leaves the GPU, until it is started again
- **AND** it receives nothing until its engine has loaded the model

### Requirement: The owner knows what they give

The command of a managed node SHALL say that the administrators of the platform will be able to run any
program on that machine, inside containers.

#### Scenario: Before joining

- **WHEN** the administrator receives the command for the machine
- **THEN** the warning is next to it

### Requirement: Limits of a managed node

The machine of a managed node SHALL reject the orders of the platform that give access to it: privileges,
folders, devices, ports, and its network or its processes. The platform MUST NOT see or change what it
has not created there. These limits MUST NOT depend on the platform.

#### Scenario: Somebody controls the platform

- **WHEN** the agent asks for a container with privileges or with a folder of the machine
- **THEN** the machine rejects it

#### Scenario: Programs of the owner

- **WHEN** the agent asks for a container, a volume or a network of the owner of the machine
- **THEN** the machine rejects it, and the owner's programs go on

### Requirement: Remove without cuts

To remove a node SHALL first wait for its answers in progress, unless the administrator asks for it to be
immediate. A node that is away SHALL be removed at once.

#### Scenario: Node with answers in progress

- **WHEN** an administrator removes a node that is writing an answer
- **THEN** the answer ends complete, and then the node and its models disappear

#### Scenario: Lost machine

- **WHEN** an administrator removes a node that does not answer
- **THEN** it is removed without waiting, and its password is no longer valid

### Requirement: One command for the life of a managed node

The owner of a managed node SHALL run its command only once. New models, engines, versions of the engines
and versions of the agent MUST NOT need anything on the machine. The platform MUST NOT be able to change
what protects the machine: only its owner can.

#### Scenario: New version of the agent

- **WHEN** the platform is upgraded and the agent of a node is of another version
- **THEN** the platform replaces it without its owner, and its engine goes on

#### Scenario: Machine that was off

- **WHEN** a machine connects after the upgrade
- **THEN** its agent is replaced then

#### Scenario: Engine that did not exist

- **WHEN** the platform offers a new engine
- **THEN** the machine can run it with the command that its owner already ran

#### Scenario: Change of the limits

- **WHEN** the platform tries to change the filter of the machine
- **THEN** the machine rejects it

#### Scenario: Restart of the machine

- **WHEN** the machine restarts
- **THEN** the platform can change its engine again, and nobody has done anything on the machine

### Requirement: Several engines on one machine

An administrator SHALL be able to have several engines at the same time on the machine of a managed node,
each one with its model, without its owner. Each engine MUST be stopped, changed and removed without
cutting the others.

#### Scenario: Second engine

- **WHEN** the administrator adds another engine to a machine that already has one
- **THEN** people can use both models, and nobody has run anything on the machine

#### Scenario: Remove only one

- **WHEN** the administrator removes one of the engines
- **THEN** the other one goes on

#### Scenario: Remove the machine

- **WHEN** the administrator removes the node that joined the machine, and it still has other engines
- **THEN** the platform rejects it and says which ones

### Requirement: GPUs of a managed node

An administrator SHALL be able to choose which GPUs of its machine a managed node uses, without its owner.
Without choosing, it uses all of them.

#### Scenario: Two models on different GPUs

- **WHEN** two nodes of a machine have different GPUs
- **THEN** each engine only sees its own

### Requirement: Models that the machine has

The owner of a managed node SHALL be able to lend the models that the machine already has. The platform MUST NOT
write in them nor delete them, and it cannot use a directory that has not been lent.

#### Scenario: Lent directory

- **WHEN** an administrator starts an engine with the models that the owner lends
- **THEN** the engine reads them from the machine, and downloads nothing

#### Scenario: Attempt to change them

- **WHEN** a container of the platform tries to write in a lent directory, or to delete it
- **THEN** it cannot

### Requirement: Images made from an engine

A managed node SHALL be able to use an image that somebody has made from the one of an engine,
also if it starts in another way or declares its own volumes.

#### Scenario: Image for an old GPU

- **WHEN** the administrator chooses an image made from the one of vLLM, that starts in another way
- **THEN** it receives the model and the options that the administrator has chosen

#### Scenario: Variable of the environment

- **WHEN** that image needs a variable, and the administrator gives it with the other options
- **THEN** the engine has it

#### Scenario: Change of options

- **WHEN** the administrator changes the options of an engine whose image declares a volume
- **THEN** the node starts it again with the new options

### Requirement: What an engine says

An administrator SHALL be able to read from the platform what the engine of a managed node says, also when
it does not start. The list of nodes MUST tell a node without an engine from one whose engine
does not answer yet.

#### Scenario: Model that does not fit

- **WHEN** the engine ends because the model does not fit in the GPU
- **THEN** the list says that it is starting, and its messages have the reason

### Requirement: Engine that hangs

An administrator SHALL be able to stop the engine of a managed node without waiting for its answers, and
keep the node.

#### Scenario: Answer that never ends

- **WHEN** an engine does not end an answer, and the administrator stops it without waiting
- **THEN** its GPU is free, the node stays, and another engine can start on it

### Requirement: Price of images and speech

The administrator SHALL be able to give a model of a node a price by image or by character. A media engine MUST NOT start
without a price.

#### Scenario: Model of images

- **WHEN** an administrator starts a model of images on a managed node with its price by image
- **THEN** a batch spends that price, with the part of the batches, for each image

#### Scenario: Without a price

- **WHEN** the order has no price
- **THEN** it fails, and says which options to use

#### Scenario: Batch that fills its engine

- **WHEN** the requests of a batch wait in an engine of images or speech
- **THEN** the batch goes on, because nobody else uses that engine

### Requirement: Price of a transcription

The administrator SHALL be able to give a model of a node a price by hour of audio.

#### Scenario: Model of transcription

- **WHEN** an administrator approves it with that price
- **THEN** each request spends the part of an hour that its recording has

### Requirement: Price of a video

The administrator SHALL be able to give a model of a node a price by minute of video.

#### Scenario: Model of video

- **WHEN** an administrator starts or approves it with that price
- **THEN** each request spends the part of a minute that its video has, by the frames that it asked for

### Requirement: Pause with several processes in the gateway

Before stopping an engine, the platform SHALL wait until every process of the gateway knows that its node is paused.

#### Scenario: Process that does not know it yet

- **WHEN** a process of the gateway still sends a request to a node that is being paused
- **THEN** the engine finishes it before it stops

### Requirement: Price of music

The administrator SHALL be able to give a model of a node a price by minute of music. An engine of music MUST NOT start without a
price.

#### Scenario: Model of music

- **WHEN** an administrator starts or approves it with that price
- **THEN** each request spends the part of a minute that its song has

### Requirement: Engine of music on a node

The options of a song SHALL reach the engine of a node, and a pause SHALL wait for the song that it is making.

#### Scenario: Song with its length

- **WHEN** a batch asks for a song of 60 seconds with its lyrics, and a managed node makes it
- **THEN** the song has those lyrics, and lasts 60 seconds

#### Scenario: Change of the model

- **WHEN** the administrator chooses another model while the engine makes a song
- **THEN** the song ends before the engine stops

### Requirement: Projects of a node

An administrator SHALL be able to choose which projects use a node, and whether it is of trust. A request SHALL only go to a node that
its project can use. The engines of the platform are for every project.

#### Scenario: Node of a project

- **WHEN** a node is only for a project, and another one asks for its model
- **THEN** the request goes to another machine with that model, or is rejected if there is none

#### Scenario: Project with sensitive data

- **WHEN** a project that only uses nodes of trust asks for a model of a node that is not of trust
- **THEN** the request does not arrive at that node

#### Scenario: Batch without a machine for it

- **WHEN** no machine that the project can use has the model of a batch
- **THEN** the batch waits, and goes on when there is one

### Requirement: Hours of a node

An administrator SHALL be able to choose the hours of the week in which a node is used. The holidays count as a Sunday.

#### Scenario: End of its hours

- **WHEN** ten minutes are left
- **THEN** the node receives nothing new, and at the end the engine of a managed node stops

#### Scenario: Start of its hours

- **WHEN** its hours come, or the machine is turned on in them
- **THEN** the engine starts, unless an administrator stopped it

#### Scenario: Machine turned on at another time

- **WHEN** the machine is turned on out of its hours
- **THEN** the engine does not start

### Requirement: The owner goes first

The owner of a machine SHALL be able to take it back from the machine itself, without an administrator, and without cutting answers.
Their files SHALL NOT pass through the platform.

#### Scenario: Program of the owner

- **WHEN** the owner runs a program with their script
- **THEN** the node receives nothing new, its answers end, its managed engine stops, and then the program starts

#### Scenario: End of the program

- **WHEN** the program ends, well or not
- **THEN** the engine starts again, and the node is used

#### Scenario: Answers that do not end

- **WHEN** the answers of a managed node have not ended in 10 minutes
- **THEN** its engine stops anyway, because the machine is theirs

#### Scenario: Requests of the owner

- **WHEN** the project of the owner asks for a model, and its machine attends the request with vLLM or SGLang
- **THEN** that request goes before the ones of the others

### Requirement: Large engines

The first start of an engine SHALL NOT fail because its image is large or the disk of the machine is slow.

#### Scenario: Container that takes minutes

- **WHEN** Docker takes more than a minute to create the container of an engine
- **THEN** the engine starts, without repeating the command

### Requirement: Engine from a published recipe

An administrator SHALL be able to start the engine of a managed node with the address of a recipe that somebody publishes. The platform SHALL show what it is going to start and who publishes it, and SHALL ask before starting it. It MUST reject a recipe
without a fixed image and a fixed revision of the model, or of an engine that it does not know, and MUST NOT take from it the key, the port nor the name of the engine.

#### Scenario: A site that is not the known one

- **WHEN** the address is of another site
- **THEN** the platform warns, and starts it if the administrator accepts

#### Scenario: Another GPU

- **WHEN** the GPU of the machine is not the one of the recipe
- **THEN** the platform says in what they are different, and starts it if the administrator accepts

#### Scenario: A file that is not the one of the recipe

- **WHEN** a downloaded file does not have the sum that the recipe says
- **THEN** the engine does not start with it, and says it

### Requirement: Recipes for a machine

An administrator SHALL be able to see the published recipes for the GPU of a managed node, the recommended ones first.

#### Scenario: A GPU without recipes

- **WHEN** there is no recipe for that GPU
- **THEN** the platform shows the ones of its generation that fit in its memory, and says that they may not work

### Requirement: A model that comes back

When all the machines of a model are away or paused, the gateway SHALL answer that it is temporary, and when to try again.

#### Scenario: The only machine of a model is off

- **WHEN** somebody asks for a model whose only machine is off
- **THEN** the answer is an error 503 with `Retry-After`, and not that it is forbidden

### Requirement: Download before the cut

When a managed node that is serving a model changes to another one, the platform SHALL download the new model before it stops the previous engine, if the new engine can download it apart.

#### Scenario: A large model

- **WHEN** an administrator changes the model of a node to one that is not on its machine
- **THEN** the previous one answers until the new one has been downloaded

#### Scenario: The download fails

- **WHEN** the new model cannot be downloaded
- **THEN** the previous one goes on, and the administrator reads why

### Requirement: Several platforms on one machine

A platform SHALL NOT be able to use, change or stop what another platform has created on the same machine.

#### Scenario: Two platforms

- **WHEN** a platform tries to mount a volume that another one has created on a machine that both use
- **THEN** the filter of the machine rejects it

#### Scenario: Machine that joined before

- **WHEN** the platform is upgraded, and a machine had joined with the label of before
- **THEN** it goes on working, and its agent is still replaced without its owner

### Requirement: What a node starts

A managed node SHALL start again the last engine that it could run. An engine whose image or model could not be downloaded MUST NOT be what it starts later.

#### Scenario: Stop and start after a failure

- **WHEN** the download of a new model fails, and later the node stops and starts
- **THEN** it starts the previous model

### Requirement: Cancel a change of engine

An administrator SHALL be able to cancel the change of an engine while its model is being downloaded, and the previous one SHALL go on.

#### Scenario: Ctrl+C during the download

- **WHEN** an administrator presses Ctrl+C while the new model is being downloaded
- **THEN** the command says that it is cancelled, nothing is left on the machine, and the previous model goes on

### Requirement: The length of each model

The platform SHALL publish the longest conversation of each model of a node when its engine says it, also if another machine has the same model.

#### Scenario: Two machines with the same model

- **WHEN** a model is published before its engine has loaded it, and another machine already has the same model
- **THEN** its length is written when its engine says it

### Requirement: One change of a node at a time

Only one command SHALL change the machine of a managed node at a time. Another one MUST end without changing anything, and say why. What the platform does by itself SHALL wait for the command.

#### Scenario: Two commands at once

- **WHEN** an administrator changes the engine of a node while another command is changing it
- **THEN** the second one ends at once, says it, and the first one goes on

#### Scenario: A command that dies

- **WHEN** the command that was changing a node is killed
- **THEN** the next one can change it

### Requirement: Recipes of every engine

A published recipe SHALL start with any engine that the platform has, always with the same files. What cannot be started yet MUST NOT be offered, and the platform SHALL say why.

#### Scenario: A model of speech

- **WHEN** an administrator gives the address of a recipe of audio.cpp
- **THEN** the machine downloads the file of the recipe, checks it, and starts the engine with its options

#### Scenario: A model of several files

- **WHEN** a recipe of stable-diffusion.cpp has a model, an encoder of texts and a decoder of images
- **THEN** each one arrives at its option

#### Scenario: A video

- **WHEN** a recipe makes videos with stable-diffusion.cpp
- **THEN** it is not in the list for a machine, and its address is rejected with the reason

#### Scenario: Two models

- **WHEN** a recipe has a draft model
- **THEN** the engine uses the version that the recipe says, and not the last one
