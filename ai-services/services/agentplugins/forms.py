from __future__ import annotations

from urllib.parse import urlparse

from django import forms
from django.conf import settings
from django.core.validators import RegexValidator
from django.utils.functional import lazy
from django.utils.text import capfirst

from .models import McpServer, Skill
from .platform import BY_NAME
from .texts import t

# The words of the addresses of its pages and of its API (queve-service.toml, urls.py): a skill cannot be called like them.
RESERVED = {"new", "platform"}
later = lazy(t, str)            # the texts of a field of a form, said when they are read


def say(form) -> None:
    """The texts of the fields that come from the model (models.py, in English), in the language of the request."""
    for name, field in form.fields.items():
        if name not in form.declared_fields:
            of_model = form._meta.model._meta.get_field(name)
            field.label, field.help_text = capfirst(t(of_model.verbose_name)), t(of_model.help_text)
            if of_model.choices:
                field.choices = [(value, t(label)) for value, label in of_model.choices]
            for validator in of_model.validators:
                if isinstance(validator, RegexValidator):
                    field.error_messages[validator.code] = t(validator.message)


class SkillForm(forms.ModelForm):
    class Meta:
        model = Skill
        fields = ["name", "title", "description", "instructions", "only_when_asked"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "instructions": forms.Textarea(attrs={"rows": 14})}

    def __init__(self, *args, project: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project          # its identifier
        say(self)

    def clean_name(self):
        name = self.cleaned_data["name"].strip().lower()
        if name in RESERVED:
            raise forms.ValidationError(t("«{0}» is reserved: choose another name.", name))
        if name in BY_NAME:
            raise forms.ValidationError(t("«{0}» is a skill of the platform: choose another name.", name))
        others = Skill.objects.filter(project_id=self.project, name=name)
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise forms.ValidationError(t("There is already a skill «{0}» in this project.", name))
        return name



def domains() -> list[str]:
    """The domains that the administration allows (CONNECTOR_DOMAINS of the settings of queve; a service alone, those
    of its settings, or none)."""
    return list(getattr(settings, "CONNECTOR_DOMAINS", ()))


def allowed_domain(host: str) -> bool:
    """Whether a host is inside the domains that the administration allows (CONNECTOR_DOMAINS): the
    same domain or one under it ("example.org" allows "library.example.org")."""
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in domains())


class McpServerForm(forms.ModelForm):
    url = forms.CharField(label=later("Address"), max_length=300,
                         help_text=later("The address of the server (MCP, by HTTP). Only of the domains that the "
                                         "administration allows."))
    key = forms.CharField(label=later("Key"), required=False, widget=forms.PasswordInput(render_value=False),
                          help_text=later("Only with «A shared key»: it is sent to the server in each call "
                                          "(Authorization: Bearer). When you change the MCP server, leave it empty to keep it."))

    class Meta:
        model = McpServer
        fields = ["name", "slug", "description", "url", "auth", "key"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "auth": forms.RadioSelect}

    def __init__(self, *args, project: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project          # its identifier
        say(self)

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        others = McpServer.objects.filter(project_id=self.project, name__iexact=name)
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise forms.ValidationError(t("There is already an MCP server «{0}» in this project.", name))
        return name

    def clean_slug(self):
        slug = (self.cleaned_data.get("slug") or "").strip().lower()
        if slug and McpServer.objects.filter(project_id=self.project, slug=slug).exclude(
                pk=self.instance.pk).exists():
            raise forms.ValidationError(t("There is already an MCP server with the short name «{0}» in this project.", slug))
        return slug                      # empty: the model proposes one from the name (models.propose_slug)

    def clean_url(self):
        url = self.cleaned_data["url"].strip()
        parsed = urlparse(url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname or " " in url:
            raise forms.ValidationError(t("Write the whole address, with https://."))
        if not allowed_domain(parsed.hostname):
            allowed = ", ".join(domains()) or t("none")
            raise forms.ValidationError(t("«{0}» is not among the domains that the administration allows: {1}.", parsed.hostname, allowed))
        if parsed.scheme == "http" and "." in parsed.hostname:
            raise forms.ValidationError(t("The address has to be https://."))
        return url

    def clean(self):
        data = super().clean()
        auth, key = data.get("auth"), (data.get("key") or "").strip()
        if auth == McpServer.Auth.KEY:
            if not key and not (self.instance.pk and self.instance.key):
                self.add_error("key", t("Write the key, or choose «None»."))
            data["key"] = key or self.instance.key
        else:
            data["key"] = ""
        return data
