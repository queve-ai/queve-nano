# Changelog

## [0.13.1](https://github.com/queve-ai/queve-nano/compare/v0.13.0...v0.13.1) (2027-01-02)


### Bug fixes

* a request that is too large does not reach the gateway ([#296](https://github.com/queve-ai/queve-nano/issues/296)) ([1988eed](https://github.com/queve-ai/queve-nano/commit/1988eed42287dadf44f7827cb3719cf822c4a658))

## [0.13.0](https://github.com/queve-ai/queve-nano/compare/v0.12.0...v0.13.0) (2027-01-02)


### Features

* each one sees their own credit, and the errors say whose limit is spent ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* keys of a project, that its owners manage ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* optional AI services in each project: experts, notebooks, documents, chat, images, sound and video ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* projects that people join by themselves, and their owners see who has joined ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* Responses and Messages, for the agents that write code ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* the owners choose what the consumers of a project can use, also with their keys ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* the project of an application is as any other, with owners, and is created with it ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))


### Bug fixes

* a project with tens of thousands of people and keys is as quick as a small one ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* the credit that is left is right at once, also just after it runs out ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))
* who asks a model whose machine is off reads that, and not an error of the gateway ([eddce37](https://github.com/queve-ai/queve-nano/commit/eddce3714bc20ab0e72b9debad06687cae1de4ee))

## [0.12.0](https://github.com/queve-ai/queve-nano/compare/v0.11.0...v0.12.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* `GET /api/queve/v1/key` has `role` in place of `owner` in its project. The applications receive `role` in each project, and also `owner` until 0.13.

### Features

* a project has owners, editors and consumers, and each person one limit ([f09ac91](https://github.com/queve-ai/queve-nano/commit/f09ac9117b1842b6921f10927642f2e4f3d17870))
* recipes of audio.cpp and stable-diffusion.cpp ([#285](https://github.com/queve-ai/queve-nano/issues/285)) ([e4ef0a2](https://github.com/queve-ai/queve-nano/commit/e4ef0a2ea02ad586ba4ec52ac7896b37a13e5487))


### Bug fixes

* a model whose machines are away answers 503 also for images, speech and the rest ([3056420](https://github.com/queve-ai/queve-nano/commit/305642056455e97c8abaee46090c9725cbfa21ea))
* no question to a model is lost when the gateway is replaced ([7f35668](https://github.com/queve-ai/queve-nano/commit/7f35668afbf4071169fd326e1ce1c54d522748eb))
* no volume without a name is left in Docker after an upgrade or after changing the edition ([7f35668](https://github.com/queve-ai/queve-nano/commit/7f35668afbf4071169fd326e1ce1c54d522748eb))
* only one command at a time changes a node, or the platform, and the other one says it ([7f35668](https://github.com/queve-ai/queve-nano/commit/7f35668afbf4071169fd326e1ce1c54d522748eb))
* the applications of before still know who is an owner, and a key says the role ([#288](https://github.com/queve-ai/queve-nano/issues/288)) ([e111668](https://github.com/queve-ai/queve-nano/commit/e11166883e13f2b9af2d6345d5d53cf3e466d5b3))
* the entry asks again while the gateway is replaced ([#278](https://github.com/queve-ai/queve-nano/issues/278)) ([9010020](https://github.com/queve-ai/queve-nano/commit/901002039c72dec232b09d02d72181c9f5022152))
* the longest conversation of a model that several machines have ([3056420](https://github.com/queve-ai/queve-nano/commit/305642056455e97c8abaee46090c9725cbfa21ea))

## [0.11.0](https://github.com/queve-ai/queve-nano/compare/v0.10.0...v0.11.0) (2026-12-30)


### Features

* a managed node downloads the next model before it stops the previous one ([3841aae](https://github.com/queve-ai/queve-nano/commit/3841aaeffbc1a1b9ad4a3608bce4570b953e1677))
* applications with their own credits, and a limit for each user ([#266](https://github.com/queve-ai/queve-nano/issues/266)) ([48fd508](https://github.com/queve-ai/queve-nano/commit/48fd508a107545beb8a9eb2956b370034afafa8e))
* choose who can use an application ([#267](https://github.com/queve-ai/queve-nano/issues/267)) ([f1bf116](https://github.com/queve-ai/queve-nano/commit/f1bf11611f3e3c22fcf5c4c0ed3a0c47302ee290))
* owners delete their project ([3841aae](https://github.com/queve-ai/queve-nano/commit/3841aaeffbc1a1b9ad4a3608bce4570b953e1677))
* start an engine from a published recipe ([d489363](https://github.com/queve-ai/queve-nano/commit/d48936356098c88f194a45774c00c45635f0943f))
* use the models of another queve-nano with one command ([#265](https://github.com/queve-ai/queve-nano/issues/265)) ([7dbf1f1](https://github.com/queve-ai/queve-nano/commit/7dbf1f143249d91f56e9a0b0a2acbd1cf4815c99))


### Bug fixes

* a model whose machines are away answers 503, and not that it is forbidden ([4cc350c](https://github.com/queve-ai/queve-nano/commit/4cc350cc825df770c1987817566fcd0db12c2a09))
* a node does not start later a model that could not be downloaded ([6ae1631](https://github.com/queve-ai/queve-nano/commit/6ae1631fe02ad64b0fe14ecd5796c2e5ed6485b4))
* a platform that is upgraded shows the new start page ([7a33590](https://github.com/queve-ai/queve-nano/commit/7a33590665d8dd20b24cd1b8f3e88f572e5ec032))
* a small budget is not shown as zero ([4cc350c](https://github.com/queve-ai/queve-nano/commit/4cc350cc825df770c1987817566fcd0db12c2a09))
* a user is the owner of their personal project ([4cc350c](https://github.com/queve-ai/queve-nano/commit/4cc350cc825df770c1987817566fcd0db12c2a09))
* a wrong request for a model of another type does not leave the others without it ([7a33590](https://github.com/queve-ai/queve-nano/commit/7a33590665d8dd20b24cd1b8f3e88f572e5ec032))
* an alert when the service of the logs stops ([4cc350c](https://github.com/queve-ai/queve-nano/commit/4cc350cc825df770c1987817566fcd0db12c2a09))
* clearer messages when an engine changes ([#272](https://github.com/queve-ai/queve-nano/issues/272)) ([e95ec0b](https://github.com/queve-ai/queve-nano/commit/e95ec0b4b514735ac4bf4ca18221969c9c811ebe))
* the commands of the script show their help, and do not read the rest of a script ([7a33590](https://github.com/queve-ai/queve-nano/commit/7a33590665d8dd20b24cd1b8f3e88f572e5ec032))
* the filter of a node waits for the container of a large engine ([2bc2314](https://github.com/queve-ai/queve-nano/commit/2bc2314db18111bc49e180eb12ac613200cb60f9))
* the guide to delete models frees the disk with the new versions of the library ([6ae1631](https://github.com/queve-ai/queve-nano/commit/6ae1631fe02ad64b0fe14ecd5796c2e5ed6485b4))
* the longest conversation of the models of the managed nodes ([d489363](https://github.com/queve-ai/queve-nano/commit/d48936356098c88f194a45774c00c45635f0943f))
* the page of a project shows the address of the API that works ([7a33590](https://github.com/queve-ai/queve-nano/commit/7a33590665d8dd20b24cd1b8f3e88f572e5ec032))
* two platforms on the same machine cannot touch each other ([3841aae](https://github.com/queve-ai/queve-nano/commit/3841aaeffbc1a1b9ad4a3608bce4570b953e1677))
* with the certificate of the organization, an upgrade does not cut everything at once ([7a33590](https://github.com/queve-ai/queve-nano/commit/7a33590665d8dd20b24cd1b8f3e88f572e5ec032))

## [0.10.0](https://github.com/queve-ai/queve-nano/compare/v0.9.0...v0.10.0) (2026-12-29)


### ⚠ BREAKING CHANGES

* `/v1` is now `/api/openai/v1`, and `/api/v1/models` and `/api/v1/key` are in `/api/queve/v1`. Change the address in your programs and applications. In the internal network of the platform, and in the file of a batch, nothing changes.

### Features

* a batch says why it waits, and can be deleted ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* a script says if a computer is ready to lend its GPU ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* an application can ask who is still active, and an administrator can change its secret ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* applications on other machines, only from the addresses that the administrator says ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* images, speech and music at once, and models only for batches ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* images, speech and transcription on old GPUs, with stable-diffusion.cpp and audio.cpp ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* order what a search finds, and classify texts, at once or in batches ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* people accept the applications that are not trusted ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* the API has two addresses, one for what OpenAI also has and another for the rest ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* the page /start, before /help, shows what a key can do and with which models ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))


### Bug fixes

* a batch goes on when its application renews its key ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* a key of a project that does not exist gets a 401, not a 503 ([0b57410](https://github.com/queve-ai/queve-nano/commit/0b574104a98f58a0ca6eecefbdc47512ec59090a))
* a platform whose address is an IP answers to browsers ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* an upgrade checks that the version exists before copying anything ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* install with a .env that only has options ([0b57410](https://github.com/queve-ai/queve-nano/commit/0b574104a98f58a0ca6eecefbdc47512ec59090a))
* start on a machine without IPv6 ([0b57410](https://github.com/queve-ai/queve-nano/commit/0b574104a98f58a0ca6eecefbdc47512ec59090a))
* the first visit can start with the chat, without staying in the sign-in ([0b57410](https://github.com/queve-ai/queve-nano/commit/0b574104a98f58a0ca6eecefbdc47512ec59090a))
* the log of the entry does not keep the codes of the sign-in ([0b57410](https://github.com/queve-ai/queve-nano/commit/0b574104a98f58a0ca6eecefbdc47512ec59090a))
* the nodes connect again in some seconds after an upgrade ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))
* what the installation says to try has the new address of the API ([#258](https://github.com/queve-ai/queve-nano/issues/258)) ([c05b1db](https://github.com/queve-ai/queve-nano/commit/c05b1db0b44bec877f111c5a4fa75a0c183a9c37))


### Performance

* llama.cpp and audio.cpp keep what they compile for an old GPU ([dcfd4eb](https://github.com/queve-ai/queve-nano/commit/dcfd4eb58821b18379a9e3bed41687b655d7a071))

## [0.9.0](https://github.com/queve-ai/queve-nano/compare/v0.8.0...v0.9.0) (2026-12-28)


### ⚠ BREAKING CHANGES

* the files of an installation that were in `layers` are in `editions`, with other names. The upgrade moves them. Only who names one of them in a `compose.override.yaml`, or has a fork, has to change its paths: `layers/models` is `editions/models-api`, `layers/web` is `editions/web-admin`, and `layers/services` is `editions/ai-services`.

### Features

* a page, /help, that says what a user has and checks their key ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* a project can have owners who have not signed in yet ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* a trial has a key, a model and an administrator of example, to try everything at once ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* applications that spend in the name of who has signed in ([#245](https://github.com/queve-ai/queve-nano/issues/245)) ([4e185b0](https://github.com/queve-ai/queve-nano/commit/4e185b036eab2ec212124dab92848b7a303b16e5))
* each model finds how many requests of batches it can take, and the dashboard shows it ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* install with the options of a .env that is already there ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* one command to install, and everything that an edition has is on by default ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* the documentation is a site ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* what each model is for, and what it costs ([3df155c](https://github.com/queve-ai/queve-nano/commit/3df155c7a5a143ee680cdc0a7adfa37929c68b56))


### Bug fixes

* a key that was deleted or has expired is not valid in GET /api/v1/key ([3df155c](https://github.com/queve-ai/queve-nano/commit/3df155c7a5a143ee680cdc0a7adfa37929c68b56))
* containers without unnecessary privileges ([#243](https://github.com/queve-ai/queve-nano/issues/243)) ([5fed57d](https://github.com/queve-ai/queve-nano/commit/5fed57d8485e5afa57fd98dfc07b6b4b951196c9))
* the administrators can use the console of Keycloak ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* the check of the platform waits while the gateway is replaced ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* the credit of the keys created in the page of LiteLLM ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* the gateway does not load its package that is not open source ([#241](https://github.com/queve-ai/queve-nano/issues/241)) ([9839810](https://github.com/queve-ai/queve-nano/commit/9839810495222eafe72113437e6ba7cb2ec31534))
* the installer says that it only works on Linux ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))
* the models added in the page of LiteLLM also give way ([df1becb](https://github.com/queve-ai/queve-nano/commit/df1becbfa54bff8d1c511a014d9a169a5771aab3))


### Other

* the code also speaks of editions ([#240](https://github.com/queve-ai/queve-nano/issues/240)) ([9dd9c97](https://github.com/queve-ai/queve-nano/commit/9dd9c97a363249f8e3ad9166fd50b0750e586f43))

## [0.8.0](https://github.com/queve-ai/queve-nano/compare/v0.7.0...v0.8.0) (2026-12-28)


### ⚠ BREAKING CHANGES

* a deployment of 0.7 or before cannot be upgraded. Install this version in another directory, and create the projects and the keys again. `upgrade` says so, and changes nothing. In production, the monitoring and the nodes are turned off by default: choose them with `MONITORING=yes` and `NODES=yes`.

### Features

* editions and modules, for whoever installs it ([#229](https://github.com/queve-ai/queve-nano/issues/229)) ([1215547](https://github.com/queve-ai/queve-nano/commit/121554731f128b65a8d5c23b5f5c2fe700be0522))
* three layers that can be installed on their own ([#225](https://github.com/queve-ai/queve-nano/issues/225)) ([987bcb2](https://github.com/queve-ai/queve-nano/commit/987bcb2fbc17ee65754be34112f809fef57023e0))
* what is left to a key ([#223](https://github.com/queve-ai/queve-nano/issues/223)) ([581b642](https://github.com/queve-ai/queve-nano/commit/581b6425c8a1130b5b909e8cd472596569f96c48))


### Bug fixes

* the credit of a key says that the gateway is busy ([#230](https://github.com/queve-ai/queve-nano/issues/230)) ([5f80712](https://github.com/queve-ai/queve-nano/commit/5f80712dc803b2a42ef6a8dd5eb6012fb35fd728))

## [0.7.0](https://github.com/queve-ai/queve-nano/compare/v0.6.0...v0.7.0) (2026-12-27)


### Features

* the flexible price, only where the requests give way ([#188](https://github.com/queve-ai/queve-nano/issues/188)) ([982d36b](https://github.com/queve-ai/queve-nano/commit/982d36bfe4ed9f0409d30c2d8e208b97ce12d48e))
* upgrade without interruptions ([#191](https://github.com/queve-ai/queve-nano/issues/191)) ([4516a71](https://github.com/queve-ai/queve-nano/commit/4516a7127efc0bb2ea21929b9a282a923fa242b5))


### Bug fixes

* **deps:** update ghcr.io/berriai/litellm docker tag to v1.115.1 (main) ([#204](https://github.com/queve-ai/queve-nano/issues/204)) ([aad3d96](https://github.com/queve-ai/queve-nano/commit/aad3d96140811bb19b65c98339ccacc979d048f8))
* **deps:** update python to v3.15 ([#210](https://github.com/queve-ai/queve-nano/issues/210)) ([b3ea513](https://github.com/queve-ai/queve-nano/commit/b3ea513d18c07321878245f6d245deaaa1f48f4d))
* say why an upgrade failed, and how to go back ([#214](https://github.com/queve-ai/queve-nano/issues/214)) ([fa36fca](https://github.com/queve-ai/queve-nano/commit/fa36fcabdb04a8b2b618202d2a9ae3c441e762d2))

## [0.6.0](https://github.com/queve-ai/queve-nano/compare/v0.5.0...v0.6.0) (2026-12-27)


### Features

* alerts by email or webhook ([#181](https://github.com/queve-ai/queve-nano/issues/181)) ([974494d](https://github.com/queve-ai/queve-nano/commit/974494d196fa4cecdb17342c11fcc489e09f90ef))
* limit the size of the logs ([#178](https://github.com/queve-ai/queve-nano/issues/178)) ([e563f30](https://github.com/queve-ai/queve-nano/commit/e563f30f8af6312ca7fad6becbc1d7d52d34b157))
* search in the logs of every service ([#183](https://github.com/queve-ai/queve-nano/issues/183)) ([0b8e8bd](https://github.com/queve-ai/queve-nano/commit/0b8e8bd1057449ccfcc163707ebfdfb81da059bb))


### Bug fixes

* the trial needs much less memory ([#185](https://github.com/queve-ai/queve-nano/issues/185)) ([7bd5d04](https://github.com/queve-ai/queve-nano/commit/7bd5d04e39fc368e65a72baed252bc1f67ed878f))

## [0.5.0](https://github.com/queve-ai/queve-nano/compare/v0.4.0...v0.5.0) (2026-12-26)


### Features

* music in the batches ([#161](https://github.com/queve-ai/queve-nano/issues/161)) ([25ffb2f](https://github.com/queve-ai/queve-nano/commit/25ffb2f085a19b833915ea10f4494067ccd0eb82))
* **nodes:** choose when a node can be used ([#169](https://github.com/queve-ai/queve-nano/issues/169)) ([f0c02c0](https://github.com/queve-ai/queve-nano/commit/f0c02c09a00301357be98e30ca0d451d8b1a7e00))
* **nodes:** choose which projects use each node ([#168](https://github.com/queve-ai/queve-nano/issues/168)) ([3e49967](https://github.com/queve-ai/queve-nano/commit/3e4996753c89f06ebdfcbbec94ee3ae6aa3b95b0))
* **nodes:** let the owner of a machine go first ([#170](https://github.com/queve-ai/queve-nano/issues/170)) ([624c1a8](https://github.com/queve-ai/queve-nano/commit/624c1a8e100c6b3638a070abe89d60985656b0ac))


### Bug fixes

* **nodes:** send the lyrics to audio.cpp and know if it is busy ([#167](https://github.com/queve-ai/queve-nano/issues/167)) ([e6e5d60](https://github.com/queve-ai/queve-nano/commit/e6e5d6097f61acd89cf99dafa989e5ae818f5836))
* wait for the long answers of the batches ([#164](https://github.com/queve-ai/queve-nano/issues/164)) ([01d2d2b](https://github.com/queve-ai/queve-nano/commit/01d2d2b929e930fc9e198c2161866fe839a6090e))

## [0.4.0](https://github.com/queve-ai/queve-nano/compare/v0.3.0...v0.4.0) (2026-12-25)


### Features

* batches of images and speech ([#145](https://github.com/queve-ai/queve-nano/issues/145)) ([6c75d40](https://github.com/queve-ai/queve-nano/commit/6c75d40d6e7bb18b567e2ddd33c8097f4e50fa64))
* batches of video ([#154](https://github.com/queve-ai/queve-nano/issues/154)) ([b9efd74](https://github.com/queve-ai/queve-nano/commit/b9efd7408604cfe4e9739646f00dd9be0d69af19))
* **batches:** hold them at peak hours and while the engine has a queue ([#133](https://github.com/queve-ai/queve-nano/issues/133)) ([3b2f38c](https://github.com/queve-ai/queve-nano/commit/3b2f38c25819a0fb9013b50aa32d708795f5f368))
* choose the GPUs of each managed node ([#131](https://github.com/queve-ai/queve-nano/issues/131)) ([f731b04](https://github.com/queve-ai/queve-nano/commit/f731b047ac58d297a7c3ea6f0839e5528314f04c))
* dashboards of the platform, with Grafana ([#136](https://github.com/queve-ai/queve-nano/issues/136)) ([f658852](https://github.com/queve-ai/queve-nano/commit/f658852ec8ae4a098501d42a45cf12a6f40d8d61))
* engines of images and speech in the managed nodes ([#149](https://github.com/queve-ai/queve-nano/issues/149)) ([61e4288](https://github.com/queve-ai/queve-nano/commit/61e428802c366ef62c2408e3488d71b30d967d89))
* files as the input of a batch, and transcription ([#151](https://github.com/queve-ai/queve-nano/issues/151)) ([d9e9c17](https://github.com/queve-ai/queve-nano/commit/d9e9c17c47f41e759615ac56dc813932e4bdacb5))
* **metrics:** the nodes and the batches that wait, with the others ([#132](https://github.com/queve-ai/queve-nano/issues/132)) ([98e3a9f](https://github.com/queve-ai/queve-nano/commit/98e3a9f66bace58a489f288bb00932a2a2ba06f5))
* several processes in the gateway ([#155](https://github.com/queve-ai/queve-nano/issues/155)) ([b5faab7](https://github.com/queve-ai/queve-nano/commit/b5faab7877a2d394004a933ea0b8b27ebaf70bba))
* stop an engine that hangs without removing its node ([#143](https://github.com/queve-ai/queve-nano/issues/143)) ([cf4619b](https://github.com/queve-ai/queve-nano/commit/cf4619b52c97e1d25108b506247bc0b499dd336f))
* use the models and the images that a machine already has ([#135](https://github.com/queve-ai/queve-nano/issues/135)) ([678edda](https://github.com/queve-ai/queve-nano/commit/678edda0128f27e47f7ea5c3705091393d0834d0))


### Bug fixes

* apply the configuration files that change ([#138](https://github.com/queve-ai/queve-nano/issues/138)) ([9bb1667](https://github.com/queve-ai/queve-nano/commit/9bb16678df3c6d995bbe7041e74874d76631aa32))
* end a batch whose key was deleted ([#157](https://github.com/queve-ai/queve-nano/issues/157)) ([19fd0d0](https://github.com/queve-ai/queve-nano/commit/19fd0d06e725cb4bcb588f6f878849ad9437c3b3))
* use in a managed node the images made from an engine ([#140](https://github.com/queve-ai/queve-nano/issues/140)) ([746b601](https://github.com/queve-ai/queve-nano/commit/746b6010206d0058d7fd55c5c18eaa29ecd479d0))

## [0.3.0](https://github.com/queve-ai/queve-nano/compare/v0.2.0...v0.3.0) (2026-12-25)


### ⚠ BREAKING CHANGES

* to upgrade from 0.2.0, download the script `queve-nano` in the directory of the configuration, and run `./queve-nano upgrade`. A trial of 0.2.0 cannot be upgraded: install another one.

### Features

* a personal project for each person, used by the chat and the API ([#72](https://github.com/queve-ai/queve-nano/issues/72)) ([5368ea4](https://github.com/queve-ai/queve-nano/commit/5368ea4b5c30c16e291ebf4dc280c417e664b80f))
* a script to deploy and operate, and the chat is optional ([#83](https://github.com/queve-ai/queve-nano/issues/83)) ([859826d](https://github.com/queve-ai/queve-nano/commit/859826dc354b81e60f7b97e41bcf148010e3a777))
* an upgrade adds the client of nano to Keycloak ([#82](https://github.com/queve-ai/queve-nano/issues/82)) ([371cac7](https://github.com/queve-ai/queve-nano/commit/371cac7d6c73a4d924c3a0724ed5eaa851f0ed3c))
* **api:** add batches ([#60](https://github.com/queve-ai/queve-nano/issues/60)) ([426e319](https://github.com/queve-ai/queve-nano/commit/426e319109e83e97aa45fe92bd80bc8282114096))
* choose from the platform the engine of a node, with Komodo ([#97](https://github.com/queve-ai/queve-nano/issues/97)) ([88bf4bc](https://github.com/queve-ai/queve-nano/commit/88bf4bc6d9682ea18d0ae683ef2a71d6e1f3502d))
* create projects and synchronize them with the gateway ([#66](https://github.com/queve-ai/queve-nano/issues/66)) ([d3c4f86](https://github.com/queve-ai/queve-nano/commit/d3c4f86cf25f2fd5a06c7bb5f521c71469884582))
* limit what the platform can do on a managed node ([#106](https://github.com/queve-ai/queve-nano/issues/106)) ([cd16f32](https://github.com/queve-ai/queve-nano/commit/cd16f32b47efd22c82aa3190070c8ad2113c20c9))
* LiteLLM is the source of the projects ([#68](https://github.com/queve-ai/queve-nano/issues/68)) ([dbc5136](https://github.com/queve-ai/queve-nano/commit/dbc5136e0c4a051010a7a9444b0c666b441f70d7))
* machines that lend their engine without opening a port ([#93](https://github.com/queve-ai/queve-nano/issues/93)) ([7b3f835](https://github.com/queve-ai/queve-nano/commit/7b3f8351cb4edc122fd7e57370c341831a5e2cee))
* **metrics:** collect the metrics of the gateway and the engines ([#54](https://github.com/queve-ai/queve-nano/issues/54)) ([58c96c3](https://github.com/queve-ai/queve-nano/commit/58c96c3b3bfff3b9bf06bc15e09cbeea554bed62))
* **models:** add recipes for vLLM, SGLang and llama.cpp ([#61](https://github.com/queve-ai/queve-nano/issues/61)) ([3f54c0f](https://github.com/queve-ai/queve-nano/commit/3f54c0f792c86f6faadfb21fe70639fb148fa217))
* **models:** add the flexible class and aliases by use ([#59](https://github.com/queve-ai/queve-nano/issues/59)) ([9eaca82](https://github.com/queve-ai/queve-nano/commit/9eaca82483044c0b2c438952598b6e3d053ef434))
* owners manage the members of their projects ([#78](https://github.com/queve-ai/queve-nano/issues/78)) ([0c2e383](https://github.com/queve-ai/queve-nano/commit/0c2e383233d95c16538b338de2ab081f2d339443))
* page of the projects of each person, in English and Spanish ([#74](https://github.com/queve-ai/queve-nano/issues/74)) ([560f29f](https://github.com/queve-ai/queve-nano/commit/560f29f1883edb5928746215c520171fbd23b281))
* people create and revoke their own keys ([#76](https://github.com/queve-ai/queve-nano/issues/76)) ([6afc45d](https://github.com/queve-ai/queve-nano/commit/6afc45d621825d4c93da762b82a84200384fa371))
* run several engines on the machine of a node ([#118](https://github.com/queve-ai/queve-nano/issues/118)) ([bc0ec69](https://github.com/queve-ai/queve-nano/commit/bc0ec69d57093f599a6bbfe0cff2a0d48b92f27a))
* trial and production deployments ([#86](https://github.com/queve-ai/queve-nano/issues/86)) ([474b595](https://github.com/queve-ai/queve-nano/commit/474b595e68a0755609571d1078da519016ec360b))
* update the agent of a node without its owner ([#116](https://github.com/queve-ai/queve-nano/issues/116)) ([d10ef4b](https://github.com/queve-ai/queve-nano/commit/d10ef4b102996759aa52e33fd7cd7d0bc2519426))


### Bug fixes

* bring back the agent of a node after a restart of its machine ([#124](https://github.com/queve-ai/queve-nano/issues/124)) ([1a966af](https://github.com/queve-ai/queve-nano/commit/1a966af8706aa5a86811d529c875008b65db1a53))
* remove a node without cutting its answers ([#110](https://github.com/queve-ai/queve-nano/issues/110)) ([8eb0195](https://github.com/queve-ai/queve-nano/commit/8eb019521496a00bd801decb25f5f97f77cb6d44))
* start the engine of a managed node on a real GPU ([#113](https://github.com/queve-ai/queve-nano/issues/113)) ([66ae5d9](https://github.com/queve-ai/queve-nano/commit/66ae5d943c8cd550e17bab5f6842ab957a65df50))

## [0.2.0](https://github.com/queve-ai/queve-nano/compare/v0.1.0...v0.2.0) (2026-12-24)


### ⚠ BREAKING CHANGES

* **deploy:** the installation is new and there is no data to migrate from 0.1.0. Remove its container with `docker rm --force queve-nano` and follow the installation in the README. A development environment created before this release has to be created again: run `docker compose down --volumes`, which deletes its data, and then `uv run nano init --secrets-only`.

### Features

* **chat:** add the web chat with a personal budget ([247130b](https://github.com/queve-ai/queve-nano/commit/247130bb43e7636f592916a854c39f560ab4be5e))
* **deploy:** deploy from the Compose file on Docker Hub ([9106a06](https://github.com/queve-ai/queve-nano/commit/9106a06f3fb57f74eeeeb609fbd59a8cb71aff32))
* **gateway:** serve a CPU model through LiteLLM ([#31](https://github.com/queve-ai/queve-nano/issues/31)) ([32ba044](https://github.com/queve-ai/queve-nano/commit/32ba044ed9b6cb58e866608638268e1e1d2ceea1))
* **identity:** sign in with an external provider through Keycloak ([399dae2](https://github.com/queve-ai/queve-nano/commit/399dae2b023bbc3366543c9c418114d9cb6ac427))

## 0.1.0 (2026-12-23)


### Features

* add the service skeleton and the development Compose ([#14](https://github.com/queve-ai/queve-nano/issues/14)) ([dfa2c36](https://github.com/queve-ai/queve-nano/commit/dfa2c36f59a755177d0c63cc576d807d78b31716))
