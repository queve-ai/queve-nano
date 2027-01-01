"""«Greetings», the example service of queve: the template of a service added to it (docs/service-development-guide.md,
13), on the SDK (queve_service, of packages/queve-service-sdk).

A page and an API in each project where a model greets whom you say; each greeting is kept, charged by queve as a job
of an immediate type, and deleted with its project. Its route, its calls back and its types of job in service.py, its
data in models.py, its manifest in queve-service.toml. The same code runs alone, against the double of queve
(scripts/service-dev.sh run), and in the services host of queve."""
