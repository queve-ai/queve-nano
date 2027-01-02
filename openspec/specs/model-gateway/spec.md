# model-gateway Specification

## Purpose

The single entry to every model: it authenticates each request, sends it to an
engine and records its spend, without keeping its content.

## Requirements

### Requirement: Single OpenAI-compatible API

The platform SHALL serve an OpenAI-compatible API under the `/api/openai/v1` path of its base
URL, and every use of a model SHALL need a gateway key.

#### Scenario: Request with a key

- **WHEN** a client sends a chat completion to `/api/openai/v1/chat/completions` with a valid key
- **THEN** the answer of the model is returned in the OpenAI format

#### Scenario: Request without a key

- **WHEN** a client sends a request without a valid key
- **THEN** the response is 401

### Requirement: Private administration API

The administration API of the gateway MUST NOT be reachable through the public
entry point, and neither MUST the paths of its API that store content (files,
memory, conversations).

#### Scenario: Administration path

- **WHEN** a client requests one of those paths through the entry point, even with the
  administrator's key
- **THEN** the gateway does not receive the request: the response is 404 or the page
  of the chat

### Requirement: Usage log

The gateway SHALL record for each request who made it, the requested model, the
deployment that served it and its cost.

#### Scenario: Spend of a request

- **WHEN** a request is answered
- **THEN** the usage log has a record with the key, the model, the deployment, the
  number of tokens and a cost greater than zero

### Requirement: No stored content

The platform MUST NOT store the content of prompts or responses in its databases,
its cache or its logs, whether the request succeeds or fails.

#### Scenario: Search for the text of a request

- **WHEN** a request that succeeds and another that fails are sent with a unique text
- **THEN** that text is not in PostgreSQL, in Redis or in the logs of any service

### Requirement: Budgets

The gateway SHALL check the budgets of the key and of its team before each request,
and SHALL reject the request with a clear error when either is exhausted.

#### Scenario: Exhausted budget

- **WHEN** a request arrives and the budget of its key or its team is exhausted
- **THEN** the response is 422, with the error type `budget_exceeded` and a message
  with the spend and the budget

#### Scenario: Redis is down

- **WHEN** Redis is not available
- **THEN** requests with an exhausted budget are still rejected, and the others are
  still served

### Requirement: Rate limits

The gateway SHALL limit the requests and the tokens per minute of a key and of a
team.

#### Scenario: Limit reached

- **WHEN** a key, or the keys of a team together, exceed their limit
- **THEN** the response is 429, and the `Retry-After` header says when to try again

### Requirement: Aliases by use

Applications SHALL be able to use an alias or an exact name. An administrator SHALL be able
to change the model of an alias without a restart and without interrupting any request.

#### Scenario: Switch

- **WHEN** the administrator changes the model of an alias while there are requests
- **THEN** none fails, and the new ones reach the new model

#### Scenario: Access of a team

- **WHEN** the model of an alias changes and a team has access to that alias
- **THEN** the team keeps using it, and nobody has to change its access

### Requirement: No internal addresses

The answers of the public API MUST NOT reveal the address of the engines.

#### Scenario: Headers of an answer

- **WHEN** an application receives an answer from a model
- **THEN** no header has the address of the engine

### Requirement: Several processes

The administrator SHALL be able to choose how many processes the gateway has, with one by default.

#### Scenario: Many requests at the same instant

- **WHEN** the gateway has several processes
- **THEN** they share the requests, and the metrics are the ones of all of them

#### Scenario: Key blocked with several processes

- **WHEN** a key is blocked
- **THEN** none of the processes accepts it

### Requirement: Credit of a key

Whoever has a key SHALL be able to know, with that key and through the API, how much it has spent, the limit that is going to
be exhausted first, what is left of it and when it is renewed. The answer SHALL NOT have data of other keys or people.

#### Scenario: Several limits

- **WHEN** a member with a limit of 2 in a project with a budget of 5 asks for the credit of their key
- **THEN** the limit is 2, and what is left is 2 less what they have spent

#### Scenario: Without credit

- **WHEN** the budget of the key is exhausted
- **THEN** the answer says that nothing is left

#### Scenario: Key that can only use the models

- **WHEN** a key that was created in the page of LiteLLM, which only lets it use the models, asks for its credit
- **THEN** it receives it as any other

#### Scenario: Wrong key

- **WHEN** the key does not exist, or is blocked
- **THEN** the answer is 401

#### Scenario: Busy gateway

- **WHEN** the gateway is too busy to answer
- **THEN** the answer is 503, and says when to try again

#### Scenario: A key that has ended

- **WHEN** somebody asks with a key that was deleted, has expired or is blocked
- **THEN** the answer is an error 401, without any data of the person nor of the project

#### Scenario: A key of a project that does not exist

- **WHEN** somebody asks with a key whose project does not exist
- **THEN** the answer is 401, and not that the gateway is busy

#### Scenario: Just after spending it

- **WHEN** a request is refused because a limit is exhausted, and somebody asks for the credit that is left
- **THEN** it is zero, in the API, in what the applications read and in the page of the project

### Requirement: Start page

Every edition SHALL have a public page, in `/start`, that says which edition it is, what a user can do with it and whom to ask, and that lets them see what a key is for: if it works, its
project, what is left and its models. The key MUST only be sent to the platform. In the edition that only has the API, it SHALL be the first page.

#### Scenario: Edition with projects

- **WHEN** a user opens it in an edition with projects
- **THEN** it takes them to their projects, where they create their keys

#### Scenario: Only the API

- **WHEN** somebody opens the address of a platform that only has the API
- **THEN** they see that they need a key, who gives it, and the address for their programs

#### Scenario: What a key can do

- **WHEN** a user writes their key in the page
- **THEN** they see its project, the credits that are left, and each thing that the platform can do, if it is at once or in a batch, with which models, and the ones that have no model

#### Scenario: Key that does not work

- **WHEN** the key is wrong or is blocked
- **THEN** the page says that it does not work

#### Scenario: Address of 0.9

- **WHEN** somebody opens `/help`
- **THEN** they arrive at this page

### Requirement: Only open source in the gateway

The gateway MUST NOT load the package `litellm-enterprise`, which its image has and whose licence is commercial, and everything that the platform offers SHALL work without it.

#### Scenario: The package is in the image

- **WHEN** the gateway starts, with an image that has the package
- **THEN** it is not loaded, and the budgets, the batches, the metrics and the administration work

#### Scenario: A new version of the gateway loads it in another way

- **WHEN** a pull request changes the version of LiteLLM, and the package can be loaded again
- **THEN** the continuous integration rejects it

### Requirement: What each model is for

Who has a key SHALL be able to know, of each model that the key can use and of each alias, its type, its description, the longest conversation, if it sees images, reasons and uses tools, and its price
in credits. What nobody has declared MUST be `null`, and never a *no*. It MUST NOT say the address of an engine, nor in which node it is.

#### Scenario: Nobody has declared it

- **WHEN** a model is added without saying if it uses tools, nor its price
- **THEN** the answer says that it is not known, and it has no price, which is different from a price of zero

#### Scenario: Several machines

- **WHEN** a model is on several machines that have different data
- **THEN** the answer says what all of them have, and the highest price
- **AND** it only counts the machines that the project of the key can use

#### Scenario: Approve a model of a node

- **WHEN** an administrator approves a model
- **THEN** its longest conversation is the one that the engine says, without writing it

### Requirement: Addresses that say what is of OpenAI

The entry point SHALL have in `/api/openai/v1` what OpenAI also has, with its format, and in `/api/queve/v1` what it does not. Each one SHALL only have its own paths. There SHALL NOT be others for the models, except the one of Anthropic for the agents that write code.

#### Scenario: Library of OpenAI

- **WHEN** a program uses the library of OpenAI with the first address and a key
- **THEN** it works without other changes

#### Scenario: Path of the other part

- **WHEN** a program asks for `/api/openai/v1/rerank`, that OpenAI does not have
- **THEN** the answer is that it does not exist

### Requirement: Agents that write code

The entry point SHALL also take the chat models in the format of Responses, of OpenAI, in `/api/openai/v1/responses`, and in that of Messages, of Anthropic, in `/api/anthropic/v1/messages`, with the same keys, limits and types of model. It MUST NOT keep the
answers, nor have any other address of them.

#### Scenario: An agent that speaks Messages

- **WHEN** a program uses the library of Anthropic with the address `/api/anthropic` and a key of the platform
- **THEN** the model answers in that format, and the spend is of the key

#### Scenario: A former answer

- **WHEN** a program asks for a former answer by its identifier
- **THEN** the answer is that it does not exist

### Requirement: Order what a search finds

The entry point SHALL offer `/api/queve/v1/rerank`, also in a batch, charged by token to the key as the other requests, and at the same price in the flexible class.

#### Scenario: Texts for a question

- **WHEN** an application sends a question and some texts to a model of the type `rerank`
- **THEN** it receives the positions of the best ones, from the best to the worst, and its key spends the tokens

### Requirement: Classify a text

The entry point SHALL offer `/api/openai/v1/decisions`, as OpenAI and also in a batch, and `/api/queve/v1/systemone`, for the models that answer questions about a text with probabilities, charged by token to the key as the other requests.

#### Scenario: Question with several classes

- **WHEN** an application sends a text, and a question with its classes
- **THEN** it receives one of them, with the probability of each one, and its key spends the tokens

### Requirement: Requests for a model of another type

The gateway SHALL reject a request for a model whose declared type is not the one of its address, before the engine receives it, and SHALL say
the right address. A wrong request of a person MUST NOT leave the others without the model.

#### Scenario: Chat with a model of transcription

- **WHEN** a person asks a model of transcription for a chat, and another one asks it for a transcription just after
- **THEN** the first one receives a 400 with the address of the transcriptions, and the second one their transcription

### Requirement: Models of another platform

An administrator SHALL be able to add with one command the models that a key can use in another queve-nano, with what that platform says about each one. The key MUST NOT be shown, nor written outside the gateway.

#### Scenario: Connect

- **WHEN** an administrator connects the platform to another one with a key of it
- **THEN** the users can ask for its models, with their type and their prices, and each one spends from their budget here

#### Scenario: Something has changed there

- **WHEN** the administrator repeats the command after a model has been added and another one removed in the other platform
- **THEN** the same happens here, and the models of this platform do not change

#### Scenario: Project with sensitive data

- **WHEN** a project that only uses trusted machines asks for a model of another platform
- **THEN** it is rejected, and nothing leaves this platform

#### Scenario: The key of the connection has no credits left

- **WHEN** a user with credits asks for a model of another platform, and it rejects the key of this one
- **THEN** the error says that an administrator has to look at it, and not that the key or the budget of the user are wrong

### Requirement: The same error in every address

The gateway SHALL answer in the same way in all its addresses that a model is away, or that another platform rejects the key of this one.

#### Scenario: An image of a model whose machine is off

- **WHEN** somebody asks for an image, a recording or a transcription, and the only machine of the model is off
- **THEN** the answer is an error 503, as in the chat

### Requirement: What is read when there is no credit

When a request is refused because a budget is exhausted, the answer SHALL say whose it is (the person in the project, the project or the key) and where it is seen when it is renewed. It MUST NOT have internal identifiers.

#### Scenario: The limit of a person

- **WHEN** a person who has spent their limit in a project asks with their key
- **THEN** they read that their limit in the project is spent, with the status 422 and the type `budget_exceeded`

### Requirement: Keys with some types of model

A key that can only use some types of model SHALL find only those in the lists of models, and a batch for another type SHALL be refused when it is created.

#### Scenario: A batch of images

- **WHEN** a key that can only use the chat creates a batch of images
- **THEN** it is refused at once, and the answer says which type is not allowed

### Requirement: Whose the spend is

Of which person a request is SHALL depend only on its key. The key of a service of the platform SHALL need to say who asks. Any other key without a person only spends from its project.

#### Scenario: Somebody says that they are another person

- **WHEN** a request says another person in its body, its headers or its metadata
- **THEN** it is ignored, and the spend is of the person of the key

#### Scenario: A service and a key

- **WHEN** a person reaches their limit in a project with a service, and then asks with their own key of that project
- **THEN** the request is rejected

#### Scenario: A service that does not say who asks

- **WHEN** a request with the key of a service does not say the person
- **THEN** it is rejected, and nothing is spent

#### Scenario: The key in another header

- **WHEN** the key of a person arrives in a header where their limit is not looked at
- **THEN** the request is rejected

### Requirement: Size of a request

The entry SHALL reject a request that is too large for the gateway to read it in memory, before it arrives to it, also if its
key is not valid. What is rejected SHALL NOT take memory of the gateway, nor make the others wait.

#### Scenario: Too large

- **WHEN** somebody sends a request of 51 MB to a model, with a key or without it
- **THEN** the answer is 413, and the gateway does not receive it

#### Scenario: A chat with images

- **WHEN** a chat has several images, and the request has less than 50 MB
- **THEN** it arrives to the gateway
