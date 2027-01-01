"""The form of the services of a project that make something from a text or a file: images, speech, transcription,
video and music (docs/design/custom-services.md, 4.13.4), which their page in the shell paints from its description
(api.py; frontend/), and what each mode does with it. The project is fixed: what is made is paid by
it.

- «Generate» (images and speech): one instruction, or a text up to MAX_CHARACTERS, is a call to its model that the page
  itself makes with the token of the person and `Prefer: respond-async, wait=N` (docs/design/custom-services.md, 2.16):
  its answer if there is room, or its job, which gives it later. What is more than one call: many images, a batch of
  /v1/images/generations of the core, which the page orders too (the Batch API, with batch_api on); a longer text, the
  deferred job of below. Without the deferred jobs (FEATURE_JOBS), `mode=now`: made here at once through the models of
  queve on behalf of the person (generate.py, ctx.models), as for a program with its key.
- «Generate when possible» (the others): a deferred job (kinds.py, create.py), at the deferred price, with its type of
  job on, which the service orders by the public API (ctx.api.jobs).
"""

from __future__ import annotations

from decimal import Decimal

from django import forms
from queve_service import features

from . import conf
from . import generate as now
from .texts import later, t

# What each page makes: its service, the type of its deferred job (the images, a batch of the core: "batch"), the
# feature that turns on its deferred mode and its texts.
KINDS = {
    "images": {"service": "image", "job": "batch", "feature": "batch_api", "title": later("Images"), "api": False,
               "help": later("Describe the image that you want. For many, upload a file with one instruction per line.")},
    "speech": {"service": "speech", "job": "speech", "feature": "jobs_speech", "title": later("Speech"), "api": False,
               "help": later("Write or upload a text (.txt or .md) and you will get an audio with the speech.")},
    "transcription": {"service": "transcription", "job": "transcription", "feature": "jobs_transcription",
                      "title": later("Transcription"), "api": False,
                      "help": later("Upload an audio or a video (up to 6 hours). You will get the text, the subtitles (SRT and VTT) "
                                    "and a JSON with the time marks.")},
    "video": {"service": "video", "job": "video_montage", "feature": "jobs_video", "title": later("Video"), "api": False,
              "help": later("Describe the scene and you will get a clip of about 5 seconds, without sound or with the narration and the "
                            "music that you ask for. It takes time: each clip uses a whole GPU for many minutes."),
              "notice": later("Sexual, violent or offensive content cannot be asked for, nor impersonating or discrediting real people. "
                              "Before making it, a model reviews the request. The video carries the mark «Made with AI» and, if you publish it, "
                              "you must keep that notice.")},
    "music": {"service": "music", "job": "music_montage", "feature": "jobs_music", "title": later("Music"), "api": False,
              "help": later("Describe the style (genre, mood, instruments, rhythm) and, if you want, write lyrics; without "
                            "lyrics it is instrumental."),
              "notice": later("Offensive content cannot be asked for, nor imitating real artists. Before making it, a model "
                              "reviews the request. The metadata of the music say that it is made with AI.")},
}
VISIBLE_HELP = later("Optional. The marks that are not seen nor heard always go; this notice is for who sees it or hears it later.")
# On a platform that puts no marks: nothing says by itself that it was made with AI.
UNMARKED = later("What is generated here comes out without any mark. If you share it, say that it is made with artificial intelligence.")
SIZES = [("1024x1024", later("Square: 1024 × 1024")), ("1280x720", later("Wide, 16:9: 1280 × 720")), ("720x1280", later("Tall, 9:16: 720 × 1280")),
         ("1152x864", later("Wide, 4:3: 1152 × 864")), ("768x768", later("Square: 768 × 768")), ("512x512", later("Square: 512 × 512"))]


class GenerateForm(forms.Form):
    text = forms.CharField(label=later("Text"), widget=forms.Textarea(attrs={"rows": 6}), required=False)
    file = forms.FileField(label=later("File"), required=False)
    quantity = forms.TypedChoiceField(label=later("Quantity"), coerce=int, initial=1, required=False,
                                      choices=[(n, str(n)) for n in range(1, 5)])
    size = forms.ChoiceField(label=later("Size"), required=False, choices=SIZES)
    voice = forms.ChoiceField(label=later("Voice"), required=False)
    format = forms.ChoiceField(label=later("Audio format"), required=False,
                               choices=[("mp3", "MP3"), ("opus", "Opus"), ("wav", "WAV")])
    # The visible label (docs/design/content-marking.md, 2.6): off unless who generates asks for it.
    visible_label = forms.BooleanField(required=False)
    language = forms.CharField(label=later("Language (optional, for example es or en)"), max_length=8, required=False)
    # Video and music
    image_consent = forms.BooleanField(
        label=later("The image is mine, or I have the permission of the people who appear in it"), required=False)
    model = forms.ChoiceField(label=later("Quality"), required=False)
    narration = forms.CharField(label=later("Narration (optional)"), widget=forms.Textarea(attrs={"rows": 3}), required=False)
    music = forms.BooleanField(label=later("Add background music"), required=False)
    music_style = forms.CharField(label=later("Style of the music (optional)"), max_length=300, required=False,
                                  help_text=later("For example, «calm piano» or «rhythmic electronic». If you do not say it, "
                                                  "it is chosen from the scene."))
    lyrics = forms.CharField(label=later("Lyrics (optional)"), widget=forms.Textarea(attrs={"rows": 6}), required=False)
    seconds = forms.IntegerField(label=later("Length (seconds)"), initial=30, required=False)
    seed = forms.IntegerField(label=later("Seed (optional)"), min_value=0, max_value=2**31 - 1, required=False,
                              help_text=later("With the same seed and the same request the result is similar. Empty, at random."))

    FIELDS = {"images": ["text", "size", "quantity", "file", "visible_label"],
              "speech": ["text", "file", "voice", "format", "visible_label"],
              "transcription": ["file", "language"],
              "video": ["text", "file", "image_consent", "model", "narration", "voice", "music", "music_style", "seed"],
              "music": ["text", "lyrics", "seconds", "format", "seed"]}

    # What is only for the deferred mode, by kind: without it, out of the form.
    LATER_ONLY = {"images": ("file",), "speech": ("format",)}

    def __init__(self, kind: str, *args, later: bool = True, marks: bool = True, narrated: bool = True, **kwargs):
        """`marks`: the platform marks what is generated; `narrated`: there is a voice for a video."""
        super().__init__(*args, **kwargs)
        self.kind = kind
        for name in list(self.fields):
            if name not in self.FIELDS[kind] or (not later and name in self.LATER_ONLY.get(kind, ())):
                del self.fields[name]
        # What a list shows first is what the page sends (the call to the model goes without passing by this form).
        for name, value in (("size", SIZES[0][0]), ("voice", conf.platform("JOBS_TTS_DEFAULT_VOICE")), ("format", "mp3")):
            if name in self.fields:
                self.fields[name].initial = value
        self._voices(kind != "video" or narrated)
        if kind == "images":
            self._images_fields(later, marks)
        if kind == "speech":
            self.fields["file"].label = t("Or a text file (.txt, .md)")
            self.fields["visible_label"].label = t("Start with a spoken notice that says that the audio was made with artificial intelligence")
            self.fields["visible_label"].help_text = VISIBLE_HELP if marks else t("Optional.")
        if kind == "transcription":
            self.fields["file"].required = True
        if kind == "video":
            self._video_fields()
        if kind == "music":
            self._music_fields()

    def _voices(self, said: bool):
        """Those of the platform; without any, that of its model. Not `said`: nobody says a narration."""
        voices = conf.platform("JOBS_TTS_VOICES")
        if "voice" in self.fields:
            self.fields["voice"].choices = voices
        if not said or not voices:
            self.fields.pop("voice", None)
        if not said:
            self.fields.pop("narration", None)

    def _images_fields(self, later: bool, marks: bool):
        self.fields["text"].label = t("Instruction")
        self.fields["text"].widget.attrs["rows"] = 3
        self.fields["quantity"].help_text = t("Up to 4 images of one instruction.")
        if later:
            self.fields["file"].label = t("Many instructions? A file with one per line")
            self.fields["file"].help_text = t("An image of each instruction, in a batch of requests, which is done "
                                               "when there is room.")
        if marks:
            self.fields["visible_label"].label = t("Put «IA» (AI) in a corner of the image")
            self.fields["visible_label"].help_text = VISIBLE_HELP
        else:                       # who draws it is who marks
            del self.fields["visible_label"]

    def _music_fields(self):
        self.fields["text"].label = t("Style")
        self.fields["text"].widget.attrs["rows"] = 2
        self.fields["text"].help_text = t("For example, «cheerful acoustic pop with guitar and claps, 110 bpm».")
        allowed = conf.admits("music")
        self.fields["lyrics"].help_text = t("Up to {0} characters, with section marks such as [Verse] or [Chorus] if you want. "
                                             "Without lyrics, the music is instrumental.", allowed.get("max_lyrics", 3000))
        shortest, longest = int(allowed.get("min_seconds") or 1), int(allowed.get("max_seconds") or 120)
        self.fields["seconds"].min_value = shortest
        self.fields["seconds"].max_value = longest
        self.fields["seconds"].widget.attrs.update(min=shortest, max=longest)
        self.fields["seconds"].help_text = t("Between {0} and {1} seconds.", shortest, longest)

    def _video_fields(self):
        models = conf.long_models("video")
        default = conf.text("MEDIA_VIDEO_DEFAULT_MODEL")
        default = default if default in models else next(iter(models), "")
        allowed = conf.admits(default)
        self.fields["text"].label = t("Description of the video")
        self.fields["text"].widget.attrs["rows"] = 4
        self.fields["text"].help_text = t("What is seen, how it moves and how the image is (shot, light, style). Better in concrete "
                                           "sentences; up to {0} characters.", allowed.get("max_prompt", 2000))
        self.fields["model"].choices = [(k, v["label"] or k) for k, v in models.items()]
        self.fields["model"].initial = default
        if "narration" in self.fields:
            self.fields["narration"].help_text = t("What a voice says over the video, up to {0} characters. If it is longer than the clip, "
                                                    "the last image stays on screen until it ends.",
                                                    conf.number("MEDIA_VIDEO_MAX_NARRATION"))
        if "voice" in self.fields:
            self.fields["voice"].label = t("Voice of the narration")
        if allowed.get("image_input"):
            self.fields["file"].label = t("Starting image (optional)")
            self.fields["file"].help_text = t("PNG or JPEG: the video starts from it. Do not upload photos of other people "
                                               "without their permission.")
            self.fields["file"].widget.attrs["accept"] = "image/png,image/jpeg"
        else:
            del self.fields["file"], self.fields["image_consent"]
        if not features.enabled("jobs_music"):
            del self.fields["music"], self.fields["music_style"]

    def prompts(self) -> list[str]:
        """The instructions of the images, each one as many times as images are wanted of it."""
        lines = [line.strip() for line in (self.cleaned_data.get("text") or "").splitlines() if line.strip()]
        return [line for line in lines for _ in range(self.cleaned_data.get("quantity") or 1)]


# The services that can also be made at once.
NOW_KINDS = {"images", "speech"}
# The call to a model that each of them is: its route, the use of its model and the most that one call takes (images,
# characters); and how long the page waits for its answer before it is a job (an image takes about 10 s).
CALLS = {"images": ("/v1/images/generations", "image", now.MAX_IMAGES),
         "speech": ("/v1/audio/speech", "tts", now.MAX_CHARACTERS)}
WAIT_SECONDS = 20


def call_of(kind: str, ctx) -> dict | None:
    """The call of the page to the model of a kind, deferred with a wait; None if the kind is not one call, or without
    the deferred jobs of queve."""
    if kind not in CALLS or not features.enabled("jobs"):
        return None
    path, use, most = CALLS[kind]
    if kind == "speech":
        most = min(most, conf.platform("MEDIA_SPEECH_AT_ONCE"))
    return {"path": path, "model": ctx.models.default(use), "max": most, "wait": WAIT_SECONDS}


def deferred_on(kind: str) -> bool:
    """Whether a kind can be ordered for later: the deferred jobs of queve on (FEATURE_JOBS), and its feature (that of
    its type of job, of the video and the music of the core, or the Batch API for the images)."""
    return features.enabled("jobs") and features.enabled(KINDS[kind]["feature"])


def unit(prices: dict, price: str, concept: str) -> Decimal:
    """What one unit of the gateway costs at once (one image, one character), from GET /prices: `price`, a model by any of
    its aliases or by its exact name, or a service."""
    for service in prices.get("services") or []:
        for row in service.get("prices") or []:
            if price in (service["id"], *service.get("aliases", ())) and row["concept"] == concept:
                return Decimal(str(row["interactive"])) / Decimal(row.get("per") or 1)
    return Decimal(0)


def now_prices(kind: str, prices: dict) -> dict:
    """What a unit costs at once (an image, a character), for the estimate of the page, with the prices in force of the
    [[price]] image and tts of the manifest; the deferred price and the end come from the estimate of the jobs."""
    if kind == "images":
        return {"unit": float(unit(prices, "image", "image")), "max": now.MAX_IMAGES}
    return {"unit": float(unit(prices, "tts", "text")), "max": now.MAX_CHARACTERS}


def make_now(form: GenerateForm, ctx) -> list:
    """Make it at once, on behalf of the person of `ctx`. Raises generate.GenerateError."""
    d = form.cleaned_data
    if form.kind == "images":
        if d.get("file"):
            raise now.GenerateError(t("With a file of instructions, a batch of requests."))
        return now.images(ctx, d.get("text") or "", d.get("size") or "1024x1024", d.get("quantity") or 1,
                          bool(d.get("visible_label")))
    text = d.get("text") or ""
    if d.get("file"):
        try:
            text = d["file"].read(now.MAX_CHARACTERS * 4 + 1).decode("utf-8")
        except UnicodeDecodeError as e:
            raise now.GenerateError(t("The file must be text in UTF-8 (.txt or .md).")) from e
    return [now.speech(ctx, text, d.get("voice") or "", bool(d.get("visible_label")))]


def later(form: GenerateForm) -> tuple[str, dict, dict]:
    """The deferred job of the form, as the API of the jobs takes it (POST /api/queve/v1/jobs; its `order`, kinds.py):
    its type, its fields and its files (create.py). Not the images: the page orders their batch."""
    d = form.cleaned_data
    upload = {"file": d["file"]} if d.get("file") else {}
    if form.kind == "speech":
        return "speech", {"text": d.get("text", ""), "voice": d.get("voice", ""),
                          "format": d.get("format") or "mp3", "visible_label": bool(d.get("visible_label"))}, upload
    if form.kind == "transcription":
        return "transcription", {"language": d.get("language", "")}, upload
    if form.kind == "video":
        return "video_montage", {"prompt": d.get("text", ""), "image_consent": bool(d.get("image_consent")),
                                 "model": d.get("model") or "", "narration": d.get("narration", ""),
                                 "voice": d.get("voice", ""), "music": bool(d.get("music")),
                                 "music_style": d.get("music_style", ""), "seed": d.get("seed")}, \
            {"image": d["file"]} if d.get("file") else {}
    return "music_montage", {"style": d.get("text", ""), "lyrics": d.get("lyrics", ""),
                             "seconds": d.get("seconds") or 30, "format": d.get("format") or "mp3",
                             "seed": d.get("seed")}, {}
