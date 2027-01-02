"""Assistants and their documents (D7): the assistants of the projects, documents with versions,
their fragments for the search, and the logs of the questions (docs/design/documents.md).

- An assistant (the model Collection: it started as a collection of documents, and its
  addresses keep that shape) is a chat with its instructions and, if wanted, its documents. It
  belongs to a project and is created by one of its owners. It is personal (only its author
  uses it) or of the project (all its members). Its public documents can be read by anyone once
  the administration approves it.
- A document is uploaded once; each replacement is a new version, and its URL does not change.
  Only the fragments of its current version are searched.
- The vectors of the fragments (pgvector) and their full-text column (configuration "spanish")
  are added by the migration on PostgreSQL only; the unit tests (SQLite) keep the vectors in
  JSON (search.py).
"""

from __future__ import annotations

import hashlib

from datetime import timedelta

from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from queve_service.fields import SealedJSONField, SealedTextField
from queve_service.ids import IDENTIFIER, PersonId, ProjectId

from .texts import later

# Said by DocumentForm (forms.py), in the language of the request.
SLUG_RULE = later("Only lowercase letters, numbers and hyphens, between 2 and 80 characters, without a hyphen at the beginning or at the end.")
slug_validator = RegexValidator(r"^[a-z0-9][a-z0-9-]{0,78}[a-z0-9]$", SLUG_RULE)



# The characters of an identifier, as those of queve (projects/addresses.py): a digit, then nine of an alphabet
# without the letters that look like others.
DIGITS, ALPHABET = "0123456789", "0123456789abcdefghjkmnpqrstvwxyz"


def new_id() -> str:
    """A new identifier of a collection, unused by any other (the default of Collection.slug, with IDENTIFIER)."""
    import secrets

    while True:
        candidate = secrets.choice(DIGITS) + "".join(secrets.choice(ALPHABET) for _ in range(9))
        if not Collection.objects.filter(slug=candidate).exists():
            return candidate

class Visibility(models.TextChoices):
    PUBLIC = "public", later("Public: anybody, without an account")
    RESTRICTED = "restricted", later("Restricted: only the members of the project")


class Scope(models.TextChoices):
    PERSONAL = "personal", later("Personal: only me")
    PROJECT = "project", later("Of the project: all its members")


class CollectionQuerySet(models.QuerySet):
    def experts(self):
        """Only the experts: the lists, the limits and the routes of the experts never take the other kinds."""
        return self.filter(kind=Collection.Kind.EXPERT)


class Collection(models.Model):
    """A collection of documents of a project. Of a kind (docs/design/documents.md, 2.5): an expert, the
    only one that is created today ("assistant" in the code); a notebook; «My documents» of a person; or those of the
    team, of who manages a shared project.
    The rules of each kind are in access.py (RULES)."""

    class Kind(models.TextChoices):
        EXPERT = "expert", "Expert"
        NOTEBOOK = "notebook", "Notebook"
        MY_DOCUMENTS = "my_documents", "My documents"
        TEAM_DOCUMENTS = "team_documents", "Documents of the team"

    class Template(models.TextChoices):
        STUDY = "study", later("Study documents")
        NORMS = "norms", later("Rules")

    # How the chat of a notebook answers (docs/design/notebooks.md, 4), as «Set up the chat» of Gemini Notebook.
    class ChatGoal(models.TextChoices):
        DEFAULT = "default", later("Default: to research and for general ideas")
        LEARNING = "learning", later("Learning guide: it helps you understand, with questions that make you think")
        CUSTOM = "custom", later("Custom: with your instructions")

    class AnswerLength(models.TextChoices):
        DEFAULT = "default", later("Usual")
        LONGER = "longer", later("Longer")
        SHORTER = "shorter", later("Shorter")

    # What the members see of a notebook of the project (docs/design/notebooks.md, 11), as the sharing of Gemini Notebook.
    class SharedView(models.TextChoices):
        NOTEBOOK = "notebook", "The whole notebook: the sources, the chat, the materials and the notes of the notebook"
        CHAT = "chat", "Only the chat"

    objects = CollectionQuerySet.as_manager()

    # Its project, by its identifier (Project.slug): the documents are in a database of their own (config/databases.py;
    # docs/design/software-architecture.md, 2.14). `project` reads it from the Governance (governance.py), once.
    project_id = ProjectId(verbose_name="project")
    kind = models.CharField("kind", max_length=16, choices=Kind.choices, default=Kind.EXPERT, db_default=Kind.EXPERT)
    # Its identifier, of the documents (new_id), with the form of those of queve. Its address is always under its
    # project, /p/<project>/experts/<identifier>/, and the API tells experts/ from projects/: it does not share the
    # space of the identifiers of the projects (docs/backlog/service-sdk.md, 10: no shared-identifiers@1).
    slug = models.CharField("identifier", max_length=80, unique=True, default=new_id, editable=False,
                            validators=[IDENTIFIER])
    name = models.CharField(later("name"), max_length=200)
    description = models.TextField(later("description"), blank=True)
    # Who uses it: only its author (created_by), or every member of the project. What is public
    # is decided document by document (the visibility), and only in an assistant of the project.
    scope = models.CharField(later("who uses it"), max_length=10, choices=Scope.choices, default=Scope.PERSONAL)
    instructions = models.TextField(
        later("instructions"), blank=True, max_length=8000,
        help_text=later("How the expert has to behave: whom it addresses, the tone, what it has to do and what not. They "
                        "are added to those of the template. Empty: only those of the template."))
    contact = models.CharField(later("whom to ask if it is not there"), max_length=200, blank=True,
                               help_text=later("For example, «the teacher of the subject» or «the office of the school»."))
    default_visibility = models.CharField(later("default visibility"), max_length=12, choices=Visibility.choices,
                                          default=Visibility.RESTRICTED)
    # Public is an explicit decision that the administration approves (section 4.2).
    public_approved = models.BooleanField("publication approved by the administrators", default=False)
    public_approved_at = models.DateTimeField(null=True, blank=True)
    public_requested = models.BooleanField("publication requested", default=False)
    chat_opens_at = models.DateTimeField(later("the chat opens"), null=True, blank=True)
    chat_closes_at = models.DateTimeField(later("the chat closes"), null=True, blank=True,
                                          help_text=later("For example, during an exam. Reading and searching are still "
                                                          "available."))
    allow_download = models.BooleanField(later("the originals can be downloaded"), default=True)
    template = models.CharField(later("template of the expert"), max_length=10, choices=Template.choices,
                                default=Template.STUDY)
    allow_general_knowledge = models.BooleanField(
        later("the expert can complete with general knowledge"), default=False,
        help_text=later("Always keeping it apart from what the documents say."))
    allow_exercises = models.BooleanField(later("the expert can solve exercises"), default=False)
    without_documents = models.BooleanField(
        later("the expert answers without documents"), default=False, db_default=False,
        help_text=later("Only with its instructions, while it has none published: for example, to help to write something. It cites nothing."))
    model = models.CharField("model", max_length=40, default="llm-chat")
    describe_figures = models.BooleanField(
        later("describe the figures when converting"), default=False,
        help_text=later("The vision model describes each figure and the description is searched as text. It takes longer."))
    embed_origins = models.TextField(
        later("websites that can embed the chat"), blank=True,
        help_text=later("One per line, such as https://www.example.org. Only with public documents, or if it can be "
                        "embedded with an account."))
    # Embedded with an account (docs/design/documents.md, 7.3): an assistant of the project, in its
    # webs, with what each person can read once they enter. The same approval as what is public.
    embed_members = models.BooleanField(
        later("it can be embedded with an account"), default=False, db_default=False,
        help_text=later("On its websites, whoever signs in with their account uses it as in queve, with what they can "
                        "read. It needs the approval of the administrators, as what is public does."))
    # Its use through the API (docs/design/documents.md, 11.2): with the keys of the members, the tokens of
    # management and the clients in other webs. Off, only in queve and in the widget. Managing it by the
    # API does not depend on it.
    api_access = models.BooleanField(
        later("API access"), default=False, db_default=False,
        help_text=later("Programs can use it with the API key of whoever asks: read its documents, search and ask, with "
                        "what that person can read. Off, it is only used in queve and in the widget."))
    # A notebook (docs/design/notebooks.md, 4): what its chat is for and how long its answers are.
    chat_goal = models.CharField(later("goal of the chat"), max_length=10, choices=ChatGoal.choices, default=ChatGoal.DEFAULT,
                                 db_default=ChatGoal.DEFAULT)
    answer_length = models.CharField(later("length of the answers"), max_length=10, choices=AnswerLength.choices,
                                     default=AnswerLength.DEFAULT, db_default=AnswerLength.DEFAULT)
    shared_view = models.CharField("what the members see", max_length=10, choices=SharedView.choices,
                                   default=SharedView.NOTEBOOK, db_default=SharedView.NOTEBOOK)
    # In a notebook of the project, whether each member generates their own materials, private and at their expense
    # (docs/design/notebooks.md, 11).
    member_materials = models.BooleanField("the members generate their own materials", default=True,
                                           db_default=True)
    terms_accepted_at = models.DateTimeField("terms accepted", null=True, blank=True)
    # Its author, by their subject (User.username); `author` reads the person.
    created_by = PersonId(blank=True, default="")
    # When the author of a personal assistant left its project: it is deleted RETENTION_LEFT_MEMBER_DAYS
    # later (retention.py), unless the author comes back.
    author_left_at = models.DateTimeField("its author left the project", null=True, blank=True)
    # Where /p/<project>/experts/ leads: the expert of the project that whoever manages it chooses
    # (docs/design/addresses.md; changes.set_default), one per project at most. None: the list of its experts.
    is_default = models.BooleanField("default expert of the project", default=False, db_default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]
        verbose_name = "expert"
        verbose_name_plural = "experts"
        constraints = [
            # «My documents»: one for each person in each project (docs/design/documents.md, 2.5).
            models.UniqueConstraint(fields=["project_id", "created_by"], condition=models.Q(kind="my_documents"),
                                    name="one_my_documents_per_person"),
            # Those of the team: one for each project.
            models.UniqueConstraint(fields=["project_id"], condition=models.Q(kind="team_documents"),
                                    name="one_team_documents_per_project"),
            models.UniqueConstraint(fields=["project_id"], condition=models.Q(is_default=True),
                                    name="one_default_expert_per_project"),
        ]

    @classmethod
    def default_of(cls, project) -> "Collection | None":
        """The expert by default of the project, or None."""
        from . import governance

        return cls.objects.filter(project_id=governance.project_id(project), is_default=True).first()

    def __str__(self) -> str:
        return self.name

    @property
    def project(self):
        """Its project (a Project of the SDK), read from the Governance once (governance.attach_projects reads
        those of many at once)."""
        if "project" not in self.__dict__:
            from . import governance

            self.__dict__["project"] = governance.project(self.project_id)
        return self.__dict__["project"]

    def refresh_from_db(self, *args, **kwargs):
        """Its fields again, and its project and its people read again from the Governance when they are used."""
        super().refresh_from_db(*args, **kwargs)
        self.__dict__.pop("project", None)
        self.__dict__.pop("_people", None)

    @project.setter
    def project(self, project) -> None:
        """A project (as the SDK gives it, or anything with its `slug`), or its identifier."""
        from . import governance

        self.project_id = governance.project_id(project) if project is not None else ""
        self.__dict__.pop("project", None)

        if isinstance(project, governance.Project):
            self.__dict__["project"] = project

    @property
    def author(self):
        """Its author (governance.Person), or None: none, or their account was deleted."""
        return _person(self, "created_by")

    def data_owner(self) -> tuple[str, str] | None:
        """Whose key of the data encrypts what is kept of it (docs/design/software-architecture.md, 2.15): that of its
        author in the project, if it is personal (storage._owner says the same of its files); that of the project, if
        not."""
        if not self.project_id:
            return None
        person = ""
        if self.scope == Scope.PERSONAL and self.created_by:
            person = self.created_by
        return self.project_id, person

    def get_absolute_url(self) -> str:
        if self.kind == self.Kind.MY_DOCUMENTS:
            return f"/p/{self.project.ref}/documents/"
        if self.kind == self.Kind.TEAM_DOCUMENTS:
            return f"/p/{self.project.ref}/documents/team/"
        if self.kind == self.Kind.NOTEBOOK:
            return f"/p/{self.project.ref}/notebooks/{self.slug}/"
        return f"/p/{self.project.ref}/experts/{self.slug}/"

    @property
    def is_available(self) -> bool:
        """The dates of the project rule: a closed project hides its assistants (section 4.1)."""
        p = self.project
        return p is not None and p.in_force

    @property
    def is_personal(self) -> bool:
        return self.scope == Scope.PERSONAL

    @property
    def is_processed(self) -> bool:
        """What the processor of documents keeps, of a person or of the team: with its room and its days without use."""
        return self.kind in PROCESSED

    @property
    def has_documents(self) -> bool:
        """Whether it has something published to search in. Without it, it is only its instructions."""
        return self.documents.filter(current_version__isnull=False).exists()

    @property
    def answers(self) -> bool:
        """Whether it can be asked: about its documents or, if who manages it wants so, only with its instructions. Never by itself: one that is
        being prepared would already answer to everybody."""
        alone = self.without_documents and self.kind == self.Kind.EXPERT and self.template == self.Template.STUDY and bool(self.instructions.strip())
        return alone or self.has_documents

    def chat_open(self, now=None) -> bool:
        now = now or timezone.now()
        return not ((self.chat_opens_at and now < self.chat_opens_at) or (self.chat_closes_at and now >= self.chat_closes_at))

    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.embed_origins.splitlines() if o.strip()]


# The kinds with the rules of the processor of documents (Collection.is_processed).
PROCESSED = (Collection.Kind.MY_DOCUMENTS, Collection.Kind.TEAM_DOCUMENTS)


class Document(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="documents",
                                   verbose_name="expert")
    slug = models.CharField(later("address"), max_length=80, validators=[slug_validator],
                            help_text=later("It is part of its URL. It stays when the document is replaced."))
    title = models.CharField(later("title"), max_length=300)
    # Empty: the visibility of the collection.
    visibility = models.CharField(later("visibility"), max_length=12, choices=Visibility.choices, blank=True,
                                  help_text=later("Empty: that of the expert."))
    current_version = models.ForeignKey("DocumentVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+", verbose_name="published version")
    position = models.IntegerField(later("order"), default=0)
    # A folder of one level, to group the documents in the app and mark a whole folder at once.
    folder = models.CharField(later("folder"), max_length=120, blank=True, default="", db_default="",
                              help_text=later("Empty: out of the folders. The documents with the same folder are grouped "
                                              "and are selected together when asking."))
    # Official source (section 5.2): where it was imported from and when.
    # The last time its person used it (opened it, downloaded it, used it in a batch), or any of the team: in
    # «My documents» and in those of the team, it goes DOCUMENTS_MY_DOCUMENTS_DAYS later (retention.py).
    used_at = models.DateTimeField("last use", default=timezone.now)
    # The batch of the AI service «Documents» that brought it (the identifier of its job), in «My documents».
    batch = models.CharField("batch", max_length=40, blank=True, default="", db_default="")
    source_url = models.URLField(later("official source"), max_length=1000, blank=True)
    source_fetched_at = models.DateTimeField("downloaded", null=True, blank=True)
    # Norms (section 6.5).
    in_force = models.BooleanField(later("in force"), default=True,
                                   help_text=later("What is repealed is not used in the answers. It can still be opened and read."))
    # The norms of its expert that seem to repeal it, and somebody has said that they do not (repeals.py): their numbers.
    kept_in_force = models.JSONField(default=list, blank=True, db_default=models.Value([], models.JSONField()))
    norm_rank = models.CharField(later("rank"), max_length=100, blank=True)
    norm_body = models.CharField(later("body"), max_length=200, blank=True)
    norm_approved_on = models.DateField(later("approved on"), null=True, blank=True)
    norm_published_in = models.CharField(later("published in"), max_length=300, blank=True)
    norm_modifies = models.CharField(later("modifies"), max_length=500, blank=True)
    norm_repeals = models.CharField(later("repeals"), max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["collection", "position", "title"]
        unique_together = [("collection", "slug")]
        verbose_name = "document"

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return f"{self.collection.get_absolute_url()}docs/{self.slug}"

    def touch(self) -> None:
        """Its person used it: in «My documents», its days start again (retention.py). At most once an hour."""
        now = timezone.now()
        if self.collection.is_processed and now - self.used_at > timedelta(hours=1):
            Document.objects.filter(pk=self.pk).update(used_at=now)
            self.used_at = now

    @property
    def effective_visibility(self) -> str:
        return self.visibility or self.collection.default_visibility

    @property
    def is_public(self) -> bool:
        """Public only once the administration has approved it, and never in a personal assistant."""
        c = self.collection
        return self.effective_visibility == Visibility.PUBLIC and c.public_approved and not c.is_personal

    @property
    def is_norm(self) -> bool:
        return self.collection.template == Collection.Template.NORMS


def _person(row, field: str):
    """The person of a field of subject of a row (PersonId), read from the Governance once."""
    cache = row.__dict__.setdefault("_people", {})
    if field not in cache:
        from . import governance

        cache[field] = governance.person(getattr(row, field))
    return cache[field]


def sha256_file(f) -> str:
    """The SHA-256 of a file open for reading, or of a path."""
    h = hashlib.sha256()
    with (open(f, "rb") if isinstance(f, (str, bytes)) or hasattr(f, "__fspath__") else f) as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class DocumentVersion(models.Model):
    class ViewPdf(models.TextChoices):
        NONE = "", "Without PDF"
        PENDING = "pending", "Being generated"
        READY = "ready", "Ready"
        FAILED = "failed", "Error"

    class Status(models.TextChoices):
        CONVERTING = "converting", later("Converting")
        REVIEW = "review", later("Waiting for review")
        INDEXING = "indexing", later("Indexing")
        PUBLISHED = "published", later("Published")
        SUPERSEDED = "superseded", later("Replaced")
        FAILED = "failed", later("Error")

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField(default=1)
    status = models.CharField("status", max_length=12, choices=Status.choices, default=Status.CONVERTING)
    original_name = models.CharField("file", max_length=255)
    original_path = models.CharField(max_length=300, help_text="Relative to DOCUMENTS_DATA_DIR")
    original_size = models.BigIntegerField(default=0)
    original_sha256 = models.CharField(max_length=64, blank=True)
    # Second representation (section 6.3): the source format to index, when the original is a PDF.
    source_name = models.CharField("source to index", max_length=255, blank=True)
    source_path = models.CharField(max_length=300, blank=True)
    # Assets of a Markdown upload (images in the ZIP), a folder of the bucket of the library (storage.py).
    assets_dir = models.CharField(max_length=300, blank=True)
    # The conversion (Markdown with "<!-- page N -->" marks), the correction of the lead and
    # the warnings for the review (section 6.5).
    markdown = models.TextField(blank=True)
    corrected_markdown = models.TextField(blank=True)
    corrected_at = models.DateTimeField(null=True, blank=True)
    corrected_by = PersonId(blank=True, default="")
    warnings = models.JSONField(default=list, blank=True)
    # What is doubtful in the conversion, each with its reason and its page (documents/processor.py), and what the AI
    # did with it in a batch: its summary and its reading card (documents/batch/document.py).
    doubts = models.JSONField(default=list, blank=True, db_default=models.Value([], output_field=models.JSONField()))
    # Encrypted with the key of the data of its collection (queve_service.fields).
    ai = SealedJSONField(default=dict, blank=True, db_default=models.Value({}, output_field=models.JSONField()))
    # Its header and its references, from GROBID and completed by DOI if it was asked (documents/bibliography.py).
    bibliography = models.JSONField(default=dict, blank=True,
                                    db_default=models.Value({}, output_field=models.JSONField()))
    # Only some pages of the original were read (those that fit in a conversation of the chat): {first, last, total}.
    page_range = models.JSONField(null=True, blank=True)
    pages = models.PositiveIntegerField(default=0)
    converter = models.CharField(max_length=40, blank=True, help_text="direct, docling…")
    convert_job_id = models.CharField(max_length=40, blank=True)
    index_job_id = models.CharField(max_length=40, blank=True)
    # The model of the vectors of its fragments: those of another one do not compare with a question. Empty: that of the settings.
    embedding_model = models.CharField(max_length=200, blank=True, default="", db_default="")
    # The PDF that the viewer shows (docs/design/documents.md, 4.4): the original if it is a PDF;
    # otherwise made by pdf-render (LibreOffice for the office documents, Chromium for the
    # converted text), a key of the bucket of the library. If it fails, the version is published all
    # the same, and the viewer shows the text.
    # (Defaults in the database too: the code before them can still add versions.)
    view_pdf_path = models.CharField(max_length=300, blank=True, default="", db_default="")
    view_pdf_status = models.CharField("PDF of the viewer", max_length=10, choices=ViewPdf.choices, blank=True,
                                       default=ViewPdf.NONE, db_default=ViewPdf.NONE)
    view_pdf_engine = models.CharField(max_length=12, blank=True, default="", db_default="",
                                       help_text="original, libreoffice, chromium")
    view_pdf_error = models.TextField(blank=True, default="", db_default="")
    render_job_id = models.CharField(max_length=40, blank=True, default="", db_default="")
    # When its fragments were placed in that PDF (Chunk.boxes).
    located_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)
    created_by = PersonId(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["document", "-number"]
        unique_together = [("document", "number")]
        verbose_name = "version"
        verbose_name_plural = "versions"

    def __str__(self) -> str:
        return f"{self.document} v{self.number}"

    def data_owner(self) -> tuple[str, str] | None:
        return self.document.collection.data_owner()

    @property
    def author(self):
        """Who uploaded it (governance.Person), or None."""
        return _person(self, "created_by")

    @property
    def text(self) -> str:
        """The Markdown that is indexed and shown: the correction, if there is one."""
        return self.corrected_markdown or self.markdown

    @property
    def extension(self) -> str:
        return self.original_name.rsplit(".", 1)[-1].lower() if "." in self.original_name else ""

    @property
    def is_pdf(self) -> bool:
        return self.extension == "pdf"

    @property
    def has_view_pdf(self) -> bool:
        return self.view_pdf_status == self.ViewPdf.READY and bool(self.view_pdf_path)


class Chunk(models.Model):
    """A fragment of a version: what the search finds and the answer cites."""

    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="chunks")
    # Denormalised for the filters of the search.
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="chunks")
    seq = models.PositiveIntegerField()
    text = models.TextField()
    heading_path = models.CharField(max_length=1000, blank=True, help_text="Rule > Title > Chapter > Art.")
    anchor = models.CharField(max_length=120, blank=True)
    page = models.PositiveIntegerField(null=True, blank=True)
    # Anchors of the articles it refers to (norms), brought with it by the search.
    refs = models.JSONField(default=list, blank=True)
    # Where it is in the PDF of the viewer (documents/locate.py): [[page, left, top, right, bottom],
    # ...] as fractions of the page from its top left corner, or [[page]] when only its page is
    # known (a block corrected by hand: the page of the located neighbour).
    boxes = models.JSONField(default=list, blank=True, db_default=models.Value([], output_field=models.JSONField()))
    text_hash = models.CharField(max_length=64, db_index=True)
    # Only without PostgreSQL (unit tests): the vector as a list. On PostgreSQL it is the column
    # "embedding" (pgvector) added by the migration.
    vector = models.JSONField(null=True, blank=True)
    embedded = models.BooleanField(default=False)

    class Meta:
        ordering = ["version", "seq"]
        unique_together = [("version", "seq")]
        indexes = [models.Index(fields=["document", "version"])]

    def __str__(self) -> str:
        return f"{self.document_id}#{self.anchor or self.seq}"

    @staticmethod
    def hash_of(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()


# -- The notebooks (docs/design/notebooks.md) -----------------------------------------------------------------

conversation_key = RegexValidator(r"^[A-Za-z0-9_-]{4,40}$", "Between 4 and 40 letters, numbers, hyphens or underscores.")


class Conversation(models.Model):
    """A conversation with an expert or with a notebook, kept in the server so that it opens the same in any device. Its key is chosen by the app, as in the browser; its messages are those that the app
    shows: the questions, the answers and the sources they cite. Only its author reads it, also in a notebook of the
    project, where each person has their own (docs/design/notebooks.md, 11)."""

    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="conversations")
    # Its person, by their subject (User.username).
    person = PersonId()
    key = models.CharField(max_length=40, validators=[conversation_key])
    # Its title and its messages, encrypted with the key of the data of the notebook (queve_service.fields).
    title = SealedTextField("title", max_length=200, blank=True)
    messages = SealedJSONField(default=list, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now, db_index=True)
    # When its person left the project: deleted RETENTION_LEFT_MEMBER_DAYS later (retention.py), unless they come back.
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        unique_together = [("collection", "person", "key")]
        verbose_name = "conversation"
        verbose_name_plural = "conversations"

    def data_owner(self) -> tuple[str, str] | None:
        return self.collection.data_owner()


class Note(models.Model):
    """A note of a notebook: written by its person, an answer of the chat kept with its citations, or a material.
    It can become a source of the notebook (a Markdown document), and then it is cited as any other. In a notebook of
    the project, the notes of who manages it are of the notebook (its members read them) and those of a member are
    private: only their author sees them (docs/design/notebooks.md, 11)."""

    class Origin(models.TextChoices):
        WRITTEN = "written", "Written"
        ANSWER = "answer", "Answer of the chat"
        MATERIAL = "material", "Material"

    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="notes")
    # Its title and its text, encrypted with the key of the data of the notebook (queve_service.fields).
    title = SealedTextField("title", max_length=200)
    text = SealedTextField("text", blank=True, max_length=100_000)
    # The sources that its text cites ([1], [2]), with the shape of the sources of an answer (service.source).
    sources = models.JSONField(default=list, blank=True)
    origin = models.CharField(max_length=10, choices=Origin.choices, default=Origin.WRITTEN)
    # The source it became, if it did.
    document = models.ForeignKey(Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = PersonId(blank=True, default="")
    private = models.BooleanField("only whoever wrote it sees it", default=False, db_default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    # A private note, when its author left the project: deleted RETENTION_LEFT_MEMBER_DAYS later (retention.py).
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "note"

    def data_owner(self) -> tuple[str, str] | None:
        return self.collection.data_owner()


class Material(models.Model):
    """What the panel «Studio» of a notebook generates from its sources, in a deferred job (notebooks.py): the
    overview of the notebook, a report, a mind map, flashcards, a quiz or the audio overview. Its result is JSON with
    the schema of its kind (prompts in notebook_prompts.py); the audio, a file of the notebook. In a notebook of the
    project, those of who manages it are of the notebook (its members use them) and those of a member are private:
    only their author sees them (docs/design/notebooks.md, 11)."""

    class Kind(models.TextChoices):
        OVERVIEW = "overview", later("Notebook overview")
        STUDY_GUIDE = "study_guide", later("Study guide")
        BRIEFING = "briefing", later("Briefing document")
        FAQ = "faq", later("Frequently asked questions")
        TIMELINE = "timeline", later("Timeline")
        MIND_MAP = "mind_map", later("Mind map")
        FLASHCARDS = "flashcards", later("Flashcards")
        QUIZ = "quiz", later("Quiz")
        AUDIO = "audio", later("Audio overview")

    class Status(models.TextChoices):
        PENDING = "pending", later("Being generated")
        READY = "ready", later("Ready")
        FAILED = "failed", later("Error")

    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="materials")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    # Its title and its result, encrypted with the key of the data of the notebook (queve_service.fields).
    title = SealedTextField("title", max_length=200, blank=True)
    # What the person asked: the focus, the difficulty, how many, the format and the length of an audio…
    options = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    job_id = models.CharField(max_length=40, blank=True)
    result = SealedJSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    # The sources it was made from ({id, title, version}), and the version of its template.
    sources = models.JSONField(default=list, blank=True)
    template = models.CharField(max_length=40, blank=True)
    # The audio, a key of the bucket of the library (storage.py).
    audio_path = models.CharField(max_length=300, blank=True)
    created_by = PersonId(blank=True, default="")
    private = models.BooleanField("only whoever generated it sees it", default=False, db_default=False)
    created_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    # A private material, when its author left the project: deleted RETENTION_LEFT_MEMBER_DAYS later (retention.py).
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "material"
        verbose_name_plural = "materials"

    def data_owner(self) -> tuple[str, str] | None:
        return self.collection.data_owner()


class QuestionLog(models.Model):
    """One question to a collection, without its content (section 11): for the metrics and the
    reports. The person is kept only as "identified or not"."""

    class Channel(models.TextChoices):
        PAGE = "page", "Pages of documents"
        WIDGET = "widget", "Widget"
        API = "api", "API"             # docs/design/documents.md, 11
        MCP = "mcp", "General chat (MCP)"     # until 28/11/2026: the experts are no longer in the chat

    class Outcome(models.TextChoices):
        ANSWERED = "answered", "Answered"
        NOT_FOUND = "not_found", "Not there"
        LIMIT = "limit", "Usage limit"
        CLOSED = "closed", "Chat closed"
        ERROR = "error", "Error"

    at = models.DateTimeField(default=timezone.now, db_index=True)
    collection = models.ForeignKey(Collection, null=True, on_delete=models.SET_NULL, related_name="+")
    collection_slug = models.CharField(max_length=80)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    anonymous = models.BooleanField(default=False)
    operation = models.CharField(max_length=20, default="ask")
    outcome = models.CharField(max_length=12, choices=Outcome.choices, default=Outcome.ANSWERED)
    model = models.CharField(max_length=40, blank=True)
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    # How many fragments the answer cites ([1], [2, 3]); empty where it is not an answer. An expert that answers
    # without citing its documents may have a broken RAG that answers «well» from memory
    # (docs/design/error-monitoring.md, 4.2).
    citations = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-at"]


class EmbedCode(models.Model):
    """A code of one use, of a few seconds, with which the frame of an embedded assistant gets the
    session of the person who has just entered in the popup of queve (docs/design/documents.md,
    7.3). Only its hash is kept; it is bound to the assistant and to the web that embeds it."""

    code_hash = models.CharField(max_length=64, unique=True)
    person = PersonId()
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="+")
    origin = models.CharField(max_length=300)
    expires_at = models.DateTimeField(db_index=True)


class DoiLookup(models.Model):
    """What Crossref and OpenAlex said of a work, shared by every batch (docs/design/documents-service.md, 8): by its
    DOI or by its normalised title and year. Also what was not found, for less time (retention.py)."""

    key = models.CharField(max_length=64, unique=True)
    query = models.JSONField(default=dict)
    result = models.JSONField(default=dict, blank=True)
    found = models.BooleanField(default=False)
    fetched_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "DOI lookup"
        verbose_name_plural = "DOI lookups"


class Visit(models.Model):
    """What a visitor without an account asked or searched in an expert (docs/design/documents.md, 9.3), for the limits
    per visitor of the documents (visitors.py): the fingerprint of the visitor that queve gives in the context (a keyed
    hash of their IP, never the address), the moment, the kind (ask, search) and the expert. Kept
    DOCUMENTS_ANONYMOUS_LOG_DAYS (retention.py). In the SDK, the limits per visitor are of the service, not of the
    Governance (docs/backlog/service-sdk.md, branch sdk-4-documents-base)."""

    at = models.DateTimeField(default=timezone.now, db_index=True)
    visitor = models.CharField(max_length=64, db_index=True)
    kind = models.CharField(max_length=10, default="ask")
    collection_slug = models.CharField(max_length=80)

    class Meta:
        ordering = ["-at"]
