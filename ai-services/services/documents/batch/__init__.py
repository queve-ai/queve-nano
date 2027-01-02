"""The AI service «Documents» (docs/design/documents-service.md): a batch of documents, converted and processed with AI
without anybody in front, kept in «My documents» of its person and delivered in a ZIP.

A batch is one job for its person (one notice, one ZIP, one cost), but each document goes apart in the queue, so that
the documents of several people take turns (9.1): its stretches of pages (documents.pages, on docling), then, when
they are all converted, what the AI does with it (documents.ai, on the model of the chat). Each part, when it ends, creates
the next of its document (on_part_done). A document that fails does not stop the batch (fatal_part_failure is off):
it is said in the table and in the report, and it is not charged. What is ended can be downloaded while the rest goes
on. Everything is decided before ordering: nothing waits for an answer halfway.

What each document brings, in the folder of the batch (jobs/<id>/result/documentos/<carpeta>/): its original, its
Markdown with its figures, its structured JSON (elements and doubts), its summary and its reading card. With «Keep»,
it is also a document of «My documents», published without an index, with what the AI did with it.

A type of job of the SDK (queve_service.hooks; [[job_type]] with `hooks = true` in the manifest): the batch is ordered,
followed and read by the interface of the Distribution (governance.jobs, through documents/governance.py), never with
the models of the jobs (docs/design/software-architecture.md, 2.11). What a batch does with each document is in
its `metadata` (its state), which the hooks change and the Distribution keeps; what is done before anything of it runs
(the documents taken as they are, those already in «My documents») is its preparation (Jobs.create(prepare=…)).
The names of its files are those of the job: "input/<n>.<ext>", "result/documentos/<carpeta>/…".

From top to bottom, each file imports only those after it:

- hooks.py: the type of job, which queve calls.
- order.py: the options, the estimate and the first parts of a batch.
- document.py: each document, from its conversion to its folder.
- references.py: its references and their DOI.
- result.py: the table, the report and the ZIP.
- state.py: what they share, the state of each document and the files of the batch.
"""
