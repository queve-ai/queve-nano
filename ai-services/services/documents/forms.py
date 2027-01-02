"""Forms of the assistants and their documents (docs/design/documents.md)."""

from __future__ import annotations

from django import forms
from django.conf import settings
from django.utils.text import capfirst

from queve_service import features

from .models import SLUG_RULE, Collection, Document, Scope, Visibility
from .texts import later, t

DATETIME = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


def hide_public(form: forms.Form, name: str, current: str = "", personal: bool = False) -> None:
    """Public assistants off (FEATURE_DOCUMENTS_PUBLIC), or a personal assistant: a visibility
    field does not offer "public", unless it is the value that it already has. With them off there is nothing to
    choose, and the field goes."""
    here = features.enabled("documents_public")
    if name not in form.fields or current == Visibility.PUBLIC or (here and not personal):
        return
    if not here:
        del form.fields[name]
    else:
        form.fields[name].choices = [c for c in form.fields[name].choices if c[0] != Visibility.PUBLIC]


def spoken(form: forms.Form) -> None:
    """The labels, the helps and the choices of a form, in the language of the request: its class has them in English."""
    for field in form.fields.values():
        label = str(field.label or "")
        # That of a field of a model is its verbose_name with a capital letter.
        field.label = capfirst(t(label) if t(label) != label else t(label[:1].lower() + label[1:]))
        field.help_text = t(str(field.help_text or ""))
        if hasattr(field, "choices"):
            field.choices = [(value, t(str(said))) for value, said in field.choices]


def clean_folder(value) -> str:
    """The name of a folder: one line, without repeated spaces, at most 120 characters."""
    return " ".join(str(value or "").split())[:120]


# The helps of an expert where nothing can be public: neither the public, nor who approves it, nor the widget.
WITHOUT_PUBLIC = {
    "accept_terms": later("I will only upload material of my own or with a licence that allows it. Whoever asks will know "
                          "that an AI answers, which can be wrong."),
    "scope": later("Personal: only you use it, within this project. Of the project: all its members use it."),
    "api_access": later("Programs can use it with the API key of whoever asks: read its documents, search and ask, with "
                        "what that person can read. Off, it is only used on the web."),
}


class CollectionForm(forms.ModelForm):
    accept_terms = forms.BooleanField(
        label=later("I accept the terms of use"), required=False,
        help_text=later("I will only upload material of my own or with a licence that allows it, and with more care if it "
                        "is going to be public. Whoever asks will know that an AI answers, which can be wrong."))

    class Meta:
        model = Collection
        fields = ["name", "description", "scope", "instructions", "contact", "default_visibility",
                  "chat_opens_at", "chat_closes_at", "allow_download", "template", "allow_general_knowledge",
                  "allow_exercises", "without_documents", "model", "describe_figures", "embed_origins", "embed_members", "api_access"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "embed_origins": forms.Textarea(attrs={"rows": 3}),
                   "instructions": forms.Textarea(attrs={"rows": 8}),
                   "chat_opens_at": DATETIME, "chat_closes_at": DATETIME}
        help_texts = {
            "scope": later("Personal: only you use it, within this project. Of the project: all its members use it, and "
                           "its documents can also be made public."),
            "default_visibility": later("Of the documents of an expert of the project. Anybody reads what is public and "
                                        "asks about it, without an account, and it needs the approval of the "
                                        "administrators."),
            "template": later("The rules with which it answers about its documents. Without documents, only the "
                              "instructions count."),
        }

    def __init__(self, *args, project=None, member=False, **kwargs):
        super().__init__(*args, **kwargs)
        project = project or self.instance.project
        # A member who is not an owner: always personal, so nothing public nor embedded
        # (docs/design/custom-services.md, 4.2).
        self.member = member
        if member:
            import copy

            hidden = ("scope", "default_visibility", "embed_origins", "embed_members")
            for name in hidden:
                self.fields.pop(name, None)
            # The model form must not write them either (construct_instance follows Meta.fields).
            self._meta = copy.copy(self._meta)
            self._meta.fields = [f for f in self._meta.fields if f not in hidden]
        # The models of the project, among those that the assistants can use.
        self.fields["model"] = model_field(project, self.instance.model if self.instance.pk else "")
        for name in ("chat_opens_at", "chat_closes_at"):
            self.fields[name].input_formats = ["%Y-%m-%dT%H:%M"]
        if self.instance.pk and self.instance.terms_accepted_at:
            del self.fields["accept_terms"]
        if "default_visibility" in self.fields:
            hide_public(self, "default_visibility", self.instance.default_visibility)
        if not features.enabled("documents_public"):
            self.fields.pop("embed_origins", None)   # the widget is only for public collections
            self.fields.pop("embed_members", None)
            for name in WITHOUT_PUBLIC.keys() & self.fields.keys():
                self.fields[name].help_text = WITHOUT_PUBLIC[name]
        spoken(self)

    def clean_embed_origins(self):
        origins = [o.strip().rstrip("/") for o in self.cleaned_data["embed_origins"].splitlines() if o.strip()]
        for o in origins:
            if not o.startswith("https://") or "/" in o[len("https://"):] or " " in o:
                raise forms.ValidationError(t("«{0}» is not a valid website: write only https://name.domain.", o))
        return "\n".join(origins)

    def clean(self):
        data = super().clean()
        if self.member:
            self.instance.scope = data["scope"] = Scope.PERSONAL
            self.instance.default_visibility = Visibility.RESTRICTED
        if "accept_terms" in self.fields and not data.get("accept_terms"):
            self.add_error("accept_terms", t("You have to accept the terms to create the expert."))
        if data.get("scope") == Scope.PERSONAL:
            public_documents = self.instance.pk and self.instance.documents.filter(visibility=Visibility.PUBLIC).exists()
            if data.get("embed_members"):
                self.add_error("embed_members", t("A personal expert cannot be embedded: make it of the project."))
            if data.get("default_visibility") == Visibility.PUBLIC or public_documents:
                self.add_error("scope", t("A personal expert cannot have public documents: make it of the project, or "
                                          "leave its documents as restricted."))
        if data.get("without_documents") and not (data.get("instructions") or "").strip():
            self.add_error("without_documents", t("Write its instructions: without documents, they are all that it has."))
        if data.get("without_documents") and data.get("template") == Collection.Template.NORMS:
            self.add_error("without_documents", t("An expert of rules only answers with its rules."))
        opens, closes = data.get("chat_opens_at"), data.get("chat_closes_at")
        if opens and closes and closes <= opens:
            self.add_error("chat_closes_at", t("The closing has to be after the opening."))
        return data


class UploadForm(forms.Form):
    file = forms.FileField(label=later("File"), help_text=later("Markdown (or a ZIP with a .md and its images), HTML, DOCX, "
                                                            "PDF, PPTX or text. One document for each unit (a topic, a "
                                                            "rule, a guide) is better."))
    title = forms.CharField(label=later("Title"), max_length=300, required=False, help_text=later("Empty: the name of the file."))
    slug = forms.SlugField(label=later("Address"), max_length=80, required=False,
                           help_text=later("Empty: suggested from the title."))
    folder = forms.CharField(label=later("Folder"), max_length=120, required=False,
                             help_text=later("Empty: out of the folders. The documents with the same folder are grouped "
                                             "and are selected together when asking."))
    visibility = forms.ChoiceField(label=later("Visibility"), required=False,
                                   choices=[("", later("That of the expert")), *Visibility.choices])
    source = forms.FileField(label=later("Source to index (optional)"), required=False,
                             help_text=later("If the file is a PDF and you have its source format (Markdown, HTML or "
                                             "DOCX), upload it here: the source is indexed and the PDF is shown."))

    def __init__(self, *args, personal: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        hide_public(self, "visibility", personal=personal)
        spoken(self)

    def clean_folder(self) -> str:
        return clean_folder(self.cleaned_data.get("folder", ""))


class ImportForm(forms.Form):
    url = forms.URLField(label=later("Address of the page or the document"), max_length=1000, assume_scheme="https",
                         help_text=later("It is kept as the official source. To update it, import it again."))
    title = forms.CharField(label=later("Title"), max_length=300, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spoken(self)


class ReplaceForm(forms.Form):
    file = forms.FileField(label=later("New version"), required=False)
    source = forms.FileField(label=later("Source to index (optional)"), required=False)
    url = forms.URLField(label=later("Or import it again from"), max_length=1000, required=False, assume_scheme="https")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spoken(self)


class DocumentForm(forms.ModelForm):
    source_url = forms.URLField(label=later("Official source"), max_length=1000, required=False, assume_scheme="https")

    class Meta:
        model = Document
        fields = ["title", "slug", "folder", "visibility", "position", "source_url", "in_force", "norm_rank", "norm_body",
                  "norm_approved_on", "norm_published_in", "norm_modifies", "norm_repeals"]
        widgets = {"norm_approved_on": forms.DateInput(attrs={"type": "date"})}

    def clean_folder(self) -> str:
        return clean_folder(self.cleaned_data.get("folder", ""))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.current_version_id:
            self.fields["slug"].disabled = True
        hide_public(self, "visibility", self.instance.visibility, personal=self.instance.collection.is_personal)
        if not self.instance.is_norm:
            for name in list(self.fields):
                if name.startswith("norm_") or name == "in_force":
                    del self.fields[name]
        self.fields["slug"].error_messages["invalid"] = t(SLUG_RULE)
        spoken(self)


class ReviewForm(forms.Form):
    markdown = forms.CharField(label=later("Conversion (Markdown)"), widget=forms.Textarea(attrs={"rows": 30}),
                               required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spoken(self)


# What each model is for, as the people who configure an expert or a notebook read it.
LABELS = {"llm-agent": later("Agents and long documents"), "llm-chat": later("General"), "llm-reasoning": later("Reasoning")}


def model_field(project, current: str = "") -> forms.ChoiceField:
    """The models that the experts and the notebooks can use (DOCUMENTS_MODELS, among those of their `uses`): queve lets
    them ask what their `uses` say, whatever the selector of the chat of the project, which is a setting of the chat
    (docs/design/model-names.md, 5)."""
    models = list(settings.DOCUMENTS_MODELS)
    if current and current not in models:
        models.append(current)
    return forms.ChoiceField(
        label=later("Model"), choices=[(m, LABELS.get(m, m)) for m in models],
        initial=settings.DOCUMENTS_DEFAULT_MODEL if settings.DOCUMENTS_DEFAULT_MODEL in models else models[0])


class NotebookForm(forms.ModelForm):
    """A notebook (docs/design/notebooks.md, 4): its name and how its chat answers, as «Set up the chat» of Gemini
    Notebook. Always personal: nothing public nor embedded."""

    class Meta:
        model = Collection
        fields = ["name", "chat_goal", "instructions", "answer_length", "model", "allow_general_knowledge",
                  "allow_exercises", "describe_figures"]
        labels = {"name": later("Name"), "instructions": later("Your instructions"),
                  "allow_general_knowledge": later("It can complete with general knowledge"),
                  "allow_exercises": later("It can solve exercises")}
        widgets = {"instructions": forms.Textarea(attrs={"rows": 6})}
        help_texts = {
            "chat_goal": later("What you want the chat for: the default one answers what you ask; the learning guide helps "
                               "you understand, step by step; the custom one follows your instructions."),
            "instructions": later("With the custom goal: the role, the tone or what it has to do. For example, «You are my "
                                  "Physics tutor: explain with examples and check that I have understood». It always "
                                  "answers from your sources and cites them."),
            "allow_general_knowledge": later("Always keeping it apart from what your sources say."),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        project = project or getattr(self.instance, "project", None)
        self.fields["model"] = model_field(project, self.instance.model if self.instance.pk else "")
        self.fields["name"].initial = t("Untitled notebook")
        spoken(self)

    def clean(self):
        data = super().clean()
        if data.get("chat_goal") == Collection.ChatGoal.CUSTOM and not (data.get("instructions") or "").strip():
            self.add_error("instructions", t("With the custom goal, write your instructions."))
        return data


class PasteForm(forms.Form):
    """A pasted text, which becomes a source (a Markdown document)."""
    title = forms.CharField(label=later("Title"), max_length=300, required=False, help_text=later("Empty: «Pasted text»."))
    text = forms.CharField(label=later("Text"), max_length=500_000, widget=forms.Textarea(attrs={"rows": 12}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spoken(self)


class NoteForm(forms.Form):
    """A note of a notebook: its title and its text, in Markdown."""
    title = forms.CharField(label=later("Title"), max_length=200, required=False, help_text=later("Empty: «Note»."))
    text = forms.CharField(label=later("Text"), max_length=100_000, required=False, widget=forms.Textarea(attrs={"rows": 12}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        spoken(self)
