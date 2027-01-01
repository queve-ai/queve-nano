"""Who reads, asks and manages what (docs/design/documents.md).

Every page and every operation of the documents service goes through an Identity: a person of
the portal, or nobody (anonymous visitors, the widget). The
documents a search may return are filtered here, before searching, never afterwards.

Each kind of collection has its rules, here and only here (RULES; docs/design/documents.md, 2.5): the experts;
«My documents» of each person, with the processor of documents (FEATURE_DOCUMENT_PROCESSOR), which only their
author uses and manages; the documents of the team, one collection for each shared project, which only its owners and
editors use and manage, while they are so (of_the_team); and the notebooks, with FEATURE_NOTEBOOKS (docs/design/notebooks.md): a personal one, only
its author uses and manages it, as a member does their own experts; one of the project, which an owner shares, its
members use and its owners manage, as an expert of the project.

An assistant (an "expert" in the interface) is personal (only its author uses it) or of the
project (all its members); what is public is read by anyone. The owners of a project create
assistants in it; its members too, only personal ones, if an owner lets them
(governance.can_create, docs/design/custom-services.md, 4.2). An assistant always has documents: without a
published one, nobody uses it, not even when it is public; only who manages it sees it, to add them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings
from django.db.models import Q, QuerySet

from queve_service import features

from . import governance
from .models import Collection, Document, Scope, Visibility
from .texts import t

Kind = Collection.Kind


@dataclass(frozen=True)
class KindRules:
    """What a kind of collection allows (docs/design/documents.md, 2.5)."""
    feature: str | None      # the feature that brings it; None: its delivery has not arrived, nobody uses it
    service: str | None      # the service with which it is created by hand (projects/access.can_create); None: nobody
    private: bool            # a personal one is only of its author: not the other owners, the administration or a token
    shared: bool             # it can be of the project: all its members use it and its owners manage it
    public: bool             # public and embedded in other webs, with the approval of the administration
    project_experts: bool    # in «All the experts of the project»
    auto_publish: bool       # each document is published when its conversion ends (the review, optional)
    indexed: bool            # its documents are indexed to search in them
    chat: bool               # it is asked
    managers: bool = False   # of the project, and only its owners and editors read it and manage it: nobody else, not even the administration

    @property
    def available(self) -> bool:
        """Whether it exists in this deployment: until then, nobody uses, manages or reads it."""
        return self.feature is not None and features.enabled(self.feature)


RULES: dict[str, KindRules] = {
    Kind.EXPERT: KindRules(feature="documents", service="experts", private=False, shared=True, public=True,
                           project_experts=True, auto_publish=False, indexed=True, chat=True),
    Kind.NOTEBOOK: KindRules(feature="notebooks", service="notebooks", private=True, shared=True, public=False,
                             project_experts=False, auto_publish=True, indexed=True, chat=True),
    # One for each person and project, created by itself at its first use (my_documents).
    Kind.MY_DOCUMENTS: KindRules(feature="document_processor", service=None, private=True, shared=False, public=False,
                                 project_experts=False, auto_publish=True, indexed=False, chat=False),
    # One for each shared project, created by itself at its first use (team_documents).
    Kind.TEAM_DOCUMENTS: KindRules(feature="document_processor", service=None, private=True, shared=False, public=False,
                                   project_experts=False, auto_publish=True, indexed=False, chat=False, managers=True),
}


def rules(collection: Collection) -> KindRules:
    return RULES[collection.kind]


def kinds(**wanted: bool) -> list[str]:
    """The kinds whose rules are those: kinds(available=True), kinds(project_experts=True)."""
    return [k for k, r in RULES.items() if r.available and all(getattr(r, n) == v for n, v in wanted.items())]


@dataclass
class Identity:
    user: governance.Person | None = None         # None: anonymous
    channel: str = "page"               # page, widget, api
    visitor: str = ""                   # keyed hash of the IP of an anonymous visitor
    _projects: set[str] | None = field(default=None, repr=False)
    # Through the API (docs/design/documents.md, 11.2): the key of a member reaches only the experts of
    # its project, and a token only those of the project it is used in (its identifier, Project.slug).
    within: str | None = None
    # A token of management: nobody, but it reads the experts of the project of `within` as an owner
    # does (those of the project, not the personal ones). It never asks: nobody would pay.
    integration: bool = False

    @property
    def anonymous(self) -> bool:
        return self.user is None or not getattr(self.user, "is_authenticated", False)

    def project_ids(self) -> set[str]:
        """The projects of which the person is an active member, by their identifiers (with `within`, only that
        one)."""
        if self.anonymous:
            return set()
        if self._projects is None:
            # With `within`, only that project is asked about: queve answers each project on its own.
            among = None if self.within is None else [self.within]
            self._projects = governance.member_projects(self.user, among)
            if self.within is not None:
                self._projects &= {self.within}
        return self._projects

    def team_ids(self) -> set[str]:
        """Of those projects, the ones whose documents of the team the person reads. Only those that have any are asked about."""
        found = Collection.objects.filter(kind__in=kinds(managers=True), project_id__in=self.project_ids())
        return {pid for pid in found.values_list("project_id", flat=True).distinct() if of_the_team(self.user, pid)}


def of_the_team(user, project) -> bool:
    """Whether the person is now an owner or an editor of a shared project (both have the role `owner` here). By their role and
    not by governance.can_manage, which is not of a key, and is of the administration."""
    if not is_active_member(user, governance.as_project(project)):
        return False
    member = governance.member(user, project)
    return member is not None and member.is_owner and not governance.as_project(project).personal


def team_documents(user, project, *, create: bool = True) -> Collection | None:
    """The documents of the team of a shared project, for one of its owners or editors. None for anybody else, and in a
    personal project."""
    return team_collection(project, create=create) if of_the_team(user, project) else None


def team_collection(project, *, create: bool = True) -> Collection | None:
    """The one collection of the team of a project, created at its first use. It is of nobody in particular (without an author),
    so nothing of it goes with a person. Who may see it, its caller looks at it (team_documents)."""
    from django.db import IntegrityError, transaction

    if not RULES[Kind.TEAM_DOCUMENTS].available:
        return None
    theirs = {"project_id": governance.project_id(project), "kind": Kind.TEAM_DOCUMENTS}
    found = Collection.objects.filter(**theirs).first()
    if found is not None or not create:
        return found
    try:
        with transaction.atomic(using=Collection.objects.db):
            return Collection.objects.create(**theirs, scope=Scope.PROJECT, name=t("Documents of the team"),
                                             model=settings.DOCUMENTS_DEFAULT_MODEL)
    except IntegrityError:          # created meanwhile by another one of the team
        return Collection.objects.get(**theirs)


def my_documents(user, project, *, create: bool = True) -> Collection | None:
    """«My documents» of a person in a project: created at its first use, if the person is an active member and
    the processor is on. None otherwise."""
    from django.db import IntegrityError, transaction

    if not RULES[Kind.MY_DOCUMENTS].available or not (user and user.is_authenticated):
        return None
    mine = {"project_id": governance.project_id(project), "created_by": user.username, "kind": Kind.MY_DOCUMENTS}
    found = Collection.objects.filter(**mine).first()
    if found is not None or not create or not is_active_member(user, project):
        return found
    try:
        with transaction.atomic(using=Collection.objects.db):
            return Collection.objects.create(project=project, created_by=user.username, kind=Kind.MY_DOCUMENTS,
                                             scope=Scope.PERSONAL, name=t("My documents"),
                                             model=settings.DOCUMENTS_DEFAULT_MODEL)
    except IntegrityError:          # created meanwhile by another request of the same person
        return Collection.objects.get(**mine)


def can_manage(user, collection: Collection) -> bool:
    """The administration, or an active owner of the project of the assistant; a personal
    assistant, only its author among them. A member who is not an owner manages their own personal
    assistants while an owner lets the members create; if the owner stops letting them, or an
    owner stops being one, they keep using them but no longer manage them."""
    if not (user and user.is_authenticated) or not rules(collection).available:
        return False
    if rules(collection).managers:
        return of_the_team(user, collection.project)
    if rules(collection).private and rules(collection).service is None:
        # Created by itself for its person («My documents»): only they, while they are a member.
        return collection.created_by == user.username and is_active_member(user, collection.project)
    if rules(collection).private and collection.is_personal and collection.created_by != user.username:
        # A personal notebook: only its author, never the other owners nor the administration
        # (docs/design/notebooks.md, 3). One of the project, its owners, as an expert of the project.
        return False
    if governance.can_manage(user, collection.project):
        return user.is_staff or not collection.is_personal or collection.created_by == user.username
    return (collection.is_personal and collection.created_by == user.username
            and governance.members_create(collection.project, rules(collection).service)
            and is_active_member(user, collection.project))


def is_active_member(user, project) -> bool:
    """Whether the person (User or subject) is an active member of the project (Project), active itself."""
    return project is not None and project.is_active and governance.is_active_member(user, project)


def by_member(user, project) -> bool:
    """Whether what this person creates in the project is a member's: personal, and within the
    limits of each member (settings.MEMBER_*)."""
    return not governance.can_manage(user, project)


def member_bytes(user, project) -> int:
    """What the documents of the personal assistants of a person in a project take."""
    from . import storage

    return sum(storage.collection_bytes(c) for c in Collection.objects.filter(
        project_id=project.id, scope=Scope.PERSONAL, created_by=user.username).exclude(kind=Kind.MY_DOCUMENTS))


def member_q(identity: Identity, prefix: str = "") -> Q:
    """Condition on Collection (or through a relation, with prefix) of the assistants that the
    person uses as a member: those of the project in their projects, and their own personal ones."""
    p = prefix
    if identity.anonymous:
        return Q(pk__in=[])
    projects = list(identity.project_ids())
    # What cannot be of the project («My documents») never goes to the project, whatever its scope says.
    return Q(**{f"{p}project_id__in": projects, f"{p}kind__in": kinds()}) & (
        Q(**{f"{p}scope": Scope.PROJECT, f"{p}kind__in": kinds(shared=True)})
        | Q(**{f"{p}created_by": identity.user.username, f"{p}kind__in": kinds(managers=False)})
        | Q(**{f"{p}kind__in": kinds(managers=True), f"{p}project_id__in": identity.team_ids()}))


def is_member(identity: Identity, collection: Collection) -> bool:
    """Whether the person uses the assistant as a member of its project (and so, at its expense
    inside their own limits): not as a visitor of what is public."""
    if identity.anonymous or collection.project_id not in identity.project_ids():
        return False
    if rules(collection).managers:
        return of_the_team(identity.user, collection.project)
    if collection.is_personal or not rules(collection).shared:
        return collection.created_by == identity.user.username
    return True


def readable_q(identity: Identity, prefix: str = "") -> Q:
    """Condition on Document (or on a model with a "document" relation, via prefix) of what the
    identity can read: public documents of approved assistants of a project, plus the restricted
    ones of the assistants that the person uses as a member. The administration reads everything.
    Through the API, only in the project of the key or of the token (`within`)."""
    p = prefix
    if identity.integration:
        # Only the experts of the project: a token never reaches a notebook, not even one of the project.
        return Q(**{f"{p}collection__project_id": identity.within, f"{p}collection__scope": Scope.PROJECT,
                    f"{p}collection__kind__in": kinds(private=False)}) & available_q(prefix)
    public_doc = (Q(**{f"{p}visibility": Visibility.PUBLIC}) |
                  Q(**{f"{p}visibility": ""}, **{f"{p}collection__default_visibility": Visibility.PUBLIC}))
    public = public_doc & Q(**{f"{p}collection__public_approved": True, f"{p}collection__scope": Scope.PROJECT,
                               f"{p}collection__kind__in": kinds(public=True)})
    if not features.enabled("documents_public"):
        # Public assistants off: nobody reads a document for being public (people still read
        # those of the assistants of their projects).
        public = Q(pk__in=[])
    q = public
    if not identity.anonymous:
        if identity.user.is_staff:
            # The administration reads everything but what is only of its author («My documents», a personal
            # notebook) or of the team: the notebooks of the project, as the experts of the project.
            q = (Q(**{f"{p}collection__kind__in": kinds(private=False)})
                 | Q(**{f"{p}collection__kind__in": kinds(shared=True), f"{p}collection__scope": Scope.PROJECT})
                 | member_q(identity, f"{p}collection__"))
        else:
            q |= member_q(identity, f"{p}collection__")
    if identity.within is not None:
        q &= Q(**{f"{p}collection__project_id": identity.within})
    return q & available_q(prefix)


def available_q(prefix: str = "") -> Q:
    """Collections of active projects (the dates of the project rule, section 4.1), of a kind whose
    delivery has arrived. The projects, from the Governance (governance.available_projects)."""
    p = prefix
    return Q(**{f"{p}collection__project_id__in": governance.available_projects(),
                f"{p}collection__kind__in": kinds()})


def readable_documents(identity: Identity, collections=None) -> QuerySet:
    """Published documents (with a current version) that the identity can read."""
    qs = Document.objects.filter(readable_q(identity), current_version__isnull=False)
    if collections is not None:
        qs = qs.filter(collection__in=collections)
    return qs.distinct()


def is_public(collection: Collection) -> bool:
    """An assistant of a project that anyone can use: public by default and approved."""
    return (features.enabled("documents_public") and rules(collection).available and rules(collection).public
            and not collection.is_personal and collection.public_approved
            and collection.default_visibility == Visibility.PUBLIC)


def can_use(identity: Identity, collection: Collection) -> bool:
    """Whether the identity can ask the assistant: it has published documents (or answers without them), and the identity
    manages it, is a member with access or can read some of them. Who manages it also opens it
    without documents (to add them), but it does not answer (service.ask)."""
    if not collection.is_available or not rules(collection).available:
        return False
    if not identity.anonymous and can_manage(identity.user, collection):
        return True
    if not collection.answers:
        return False
    if not identity.anonymous and (can_manage(identity.user, collection) or is_member(identity, collection)):
        return True
    return readable_documents(identity, [collection]).exists()


def visible_collection(identity: Identity, slug: str) -> Collection | None:
    """The assistant, if the identity can use it or manages it."""
    collection = Collection.objects.filter(slug=slug).first()
    if collection is None or not rules(collection).available:
        return None
    if not collection.is_available:
        # Closed project: only who manages it still sees it.
        manages = not identity.anonymous and can_manage(identity.user, collection)
        return collection if manages else None
    return collection if can_use(identity, collection) else None


def usable_collections(identity: Identity, kind: str = Kind.EXPERT) -> QuerySet:
    """The collections of a kind (the experts, by default) that the person uses as a member: those with published
    documents."""
    return (Collection.objects.filter(member_q(identity), kind=kind,
                                      documents__current_version__isnull=False).distinct().order_by("name"))


def usable_ids(identity: Identity, project) -> set[int]:
    """The experts of a project that the identity can use: as a member, or for what it can read. Only the experts:
    the notebooks and «My documents» of the person have lists of their own."""
    ids = set(usable_collections(identity).filter(project_id=project.id).values_list("pk", flat=True))
    ids |= set(readable_documents(identity).filter(collection__project_id=project.id, collection__kind=Kind.EXPERT)
               .values_list("collection_id", flat=True))
    return ids


def managed_q(user, project) -> Q:
    """Condition on the experts of a project that the person may manage (can_manage decides each): an
    owner, those of the project and their own; a member, their personal ones; the administration, all."""
    experts = Q(kind=Kind.EXPERT)
    if not governance.can_manage(user, project):
        return experts & Q(scope=Scope.PERSONAL, created_by=user.username)
    if not user.is_staff:
        return experts & (Q(scope=Scope.PROJECT) | Q(created_by=user.username))
    return experts


def has_restricted(collection: Collection) -> bool:
    """Whether the collection has documents that an anonymous visitor cannot read."""
    anon = readable_documents(Identity(), [collection]).values_list("pk", flat=True)
    return collection.documents.filter(current_version__isnull=False).exclude(pk__in=list(anon)).exists()
