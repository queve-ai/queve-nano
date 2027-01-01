"""Settings of the documents library: its [[setting]] of queve-service.toml (docs/service-development-guide.md, 13.7),
with the value of the environment (env/, which queve gives to its processes from the manifest: scripts/features.py
compose) or else the default of the manifest.

Imported by the settings of the portal (portal/config/settings.py) and, alone, by those of the SDK (queve_service.
settings, which import the conf.py of the service): every name in upper case becomes a Django setting (the tests change
them with `settings`). The model of each use by default (`models`): in queve, those of the catalog of compute, which
the settings of the portal give (config/compute/); alone, against a queve, those of QUEVE_MODELS
("use=model,…", which scripts/service-dev.sh takes from the catalog), or those of the double of the models
(queve_service.model_double.MODELS, the same as the catalog of cpu).
"""

import os
import tomllib
from pathlib import Path

from queve_service.settings import value

_MANIFEST = tomllib.loads((Path(__file__).resolve().parent / "queve-service.toml").read_text())


def _env(name: str, default: str = "") -> str:
    """The value of a setting of the manifest (`default`, only where the manifest leaves it empty: the models)."""
    return value(_MANIFEST, name) or default


def _alone_defaults() -> dict[str, str]:
    from queve_service.model_double import MODELS

    given = os.environ.get("QUEVE_MODELS", "")
    pairs = dict(p.split("=", 1) for p in given.split(",") if "=" in p)
    return {use: pairs.get(use, MODELS.get(use, use)) for use in ("chat", "agent", "embedding", "rerank")}


def models(defaults: dict[str, str]) -> dict[str, object]:
    """The settings of the models, with the model by default of each use (chat, agent, embedding, rerank)."""
    return {
        # Embeddings (below, its dimensions).
        "DOCUMENTS_EMBEDDING_MODEL": _env("DOCUMENTS_EMBEDDING_MODEL", defaults["embedding"]),
        # The reranker of the search.
        "DOCUMENTS_RERANK_MODEL": _env("DOCUMENTS_RERANK_MODEL", defaults["rerank"]),
        # The answers: the model by default of an expert and of the chat of a notebook, that of the agents (it asks the
        # tools and holds whole sources), and those they may choose: once each, where one model is of both uses.
        "DOCUMENTS_DEFAULT_MODEL": _env("DOCUMENTS_DEFAULT_MODEL", defaults["agent"]),
        "DOCUMENTS_MODELS": list(dict.fromkeys(
            _env("DOCUMENTS_MODELS", f"{defaults['agent']},{defaults['chat']}").split(","))),
        # Who describes the figures of a document when the model of its expert does not see images.
        "DOCUMENTS_FIGURES_MODEL": _env("DOCUMENTS_FIGURES_MODEL", defaults["chat"]),
        # The model of the materials of the notebooks (and of the script of the audio overview).
        "DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL": _env("DOCUMENTS_NOTEBOOKS_MATERIALS_MODEL", defaults["chat"]),
    }


globals().update(models(_alone_defaults()))


# Upload limits (docs/design/documents.md).
DOCUMENTS_MAX_FILE_BYTES = int(_env("DOCUMENTS_MAX_FILE_MB")) * 1024 * 1024
DOCUMENTS_MAX_COLLECTION_BYTES = int(_env("DOCUMENTS_MAX_COLLECTION_MB")) * 1024 * 1024
# The room of all the assistants of a project is a field of the project (Project.storage_mb).
# Import from a URL: maximum time and size of the download.
DOCUMENTS_IMPORT_TIMEOUT = float(_env("DOCUMENTS_IMPORT_TIMEOUT"))

# Embeddings: dimensions of the vectors of the embedding model (bge-m3: 1024). The column of
# the vectors is created with them; after changing them, manage.py documents_vectors, and the documents published again.
DOCUMENTS_EMBEDDING_DIMENSIONS = int(_env("DOCUMENTS_EMBEDDING_DIMENSIONS"))
# Texts per embedding request, and requests per part of the index job.
DOCUMENTS_EMBED_BATCH = int(_env("DOCUMENTS_EMBED_BATCH"))
DOCUMENTS_EMBED_LINES_PER_PART = int(_env("DOCUMENTS_EMBED_LINES_PER_PART"))
# Prefixes some embedding models need (e5: "query: " and "passage: "); empty for bge-m3.
DOCUMENTS_QUERY_PREFIX = _env("DOCUMENTS_QUERY_PREFIX")
DOCUMENTS_PASSAGE_PREFIX = _env("DOCUMENTS_PASSAGE_PREFIX")

# Chunking (docs/design/documents.md): target and maximum size of a chunk, in characters.
DOCUMENTS_CHUNK_TARGET = int(_env("DOCUMENTS_CHUNK_TARGET"))
DOCUMENTS_CHUNK_MAX = int(_env("DOCUMENTS_CHUNK_MAX"))
# A chunk shorter than this also passes its whole section as context (small-to-big).
DOCUMENTS_SMALL_CHUNK = int(_env("DOCUMENTS_SMALL_CHUNK"))

# Search (docs/design/documents.md).
DOCUMENTS_CANDIDATES = int(_env("DOCUMENTS_CANDIDATES"))
DOCUMENTS_TOP_K = int(_env("DOCUMENTS_TOP_K"))
# Score of the best fragment after the reranker (bge, raw logits) under which a search is of low confidence. The RAG
# answers "no consta" under DOCUMENTS_RERANK_THRESHOLD; the agent gets the passages with a warning under its own,
# -2: calibrated in the study of the agents, too low for the RAG, which would answer what the documents do not say.
DOCUMENTS_RERANK_THRESHOLD = float(_env("DOCUMENTS_RERANK_THRESHOLD"))
DOCUMENTS_AGENT_RERANK_THRESHOLD = float(_env("DOCUMENTS_AGENT_RERANK_THRESHOLD"))
# A reranker that fails is not asked again for this long: every search would wait its timeout (30 s) for nothing.
DOCUMENTS_RERANK_RETRY_AFTER = float(_env("DOCUMENTS_RERANK_RETRY_AFTER"))
# Conversion: describe the figures of a PDF with many (slides) even if the expert does not ask for it, when its model
# sees images (ingest.describes_figures).
DOCUMENTS_DESCRIBE_FIGURES_AUTO = _env("DOCUMENTS_DESCRIBE_FIGURES_AUTO").lower() in ("1", "true", "yes")
# The agent checks its answer before giving it (agent.CHECKS): more complete, about a fifth less capacity.
DOCUMENTS_AGENT_CHECKS = _env("DOCUMENTS_AGENT_CHECKS").lower() in ("1", "true", "yes")

# Answers: models and their context, in characters, for the summary of a whole document.
DOCUMENTS_SUMMARY_MAX_CHARACTERS = int(_env("DOCUMENTS_SUMMARY_MAX_CHARACTERS"))
# 1200 cut one answer in eight about two norms that refer to each other (the experts of the example documents).
DOCUMENTS_ANSWER_MAX_TOKENS = int(_env("DOCUMENTS_ANSWER_MAX_TOKENS"))

# How an expert answers (docs/design/documents.md, 5.4): "agent", a model that searches, reads and cites with tools
# (agent.py), right in more than 90 % of the questions in the study «Agentes para consultar documentos»; "rag", one
# search and one answer, faster but right in 44 %. The
# agent: how many calls to the tools at most, the tokens of each turn (with its reasoning), and whether the service
# searches the question before the first turn.
DOCUMENTS_ANSWER_STRATEGY = _env("DOCUMENTS_ANSWER_STRATEGY")
DOCUMENTS_AGENT_MAX_STEPS = int(_env("DOCUMENTS_AGENT_MAX_STEPS"))
DOCUMENTS_AGENT_MAX_TOKENS = int(_env("DOCUMENTS_AGENT_MAX_TOKENS"))
DOCUMENTS_AGENT_PRESEARCH = _env("DOCUMENTS_AGENT_PRESEARCH") not in ("0", "false", "no")

# Notebooks (docs/design/notebooks.md): sources of each notebook; what the selected sources may have at most to go
# whole to the model (more, and the chat searches in them, as an expert does); what the model of the materials (and of
# the script of the audio overview) reads at most (its model, above: models).
DOCUMENTS_NOTEBOOKS_SOURCES_MAX = int(_env("DOCUMENTS_NOTEBOOKS_SOURCES_MAX"))
DOCUMENTS_NOTEBOOKS_CONTEXT_MAX_CHARACTERS = int(_env("DOCUMENTS_NOTEBOOKS_CONTEXT_MAX_CHARACTERS"))
DOCUMENTS_NOTEBOOKS_MATERIALS_MAX_CHARACTERS = int(_env("DOCUMENTS_NOTEBOOKS_MATERIALS_MAX_CHARACTERS"))

# The key of the service in the gateway (embeddings of the questions, reranker: governance.service_inference); the
# answers go on behalf of who pays them, the project of the assistant (governance.inference; docs/design/documents.md).
DOCUMENTS_GATEWAY_KEY = os.environ.get("DOCUMENTS_GATEWAY_KEY", "")

# Public use: the turns of a conversation and the size of a question. What it may spend is a part of the quota of the
# project of each assistant (PUBLIC_USE_SHARE); the limits per visitor without an account are of the documents
# (visitors.py): questions a minute and a day, searches a minute.
DOCUMENTS_MAX_TURNS = int(_env("DOCUMENTS_MAX_TURNS"))
DOCUMENTS_MAX_QUESTION = int(_env("DOCUMENTS_MAX_QUESTION"))
DOCUMENTS_VISITOR_PER_MINUTE = int(_env("DOCUMENTS_VISITOR_PER_MINUTE"))
DOCUMENTS_VISITOR_PER_DAY = int(_env("DOCUMENTS_VISITOR_PER_DAY"))
DOCUMENTS_VISITOR_SEARCH_PER_MINUTE = int(_env("DOCUMENTS_VISITOR_SEARCH_PER_MINUTE"))

# What a member who is not an owner can create in each project, when an owner lets the members create
# (docs/design/custom-services.md, 4.2): experts and notebooks.
DOCUMENTS_MEMBER_MAX_EXPERTS = int(_env("DOCUMENTS_MEMBER_MAX_EXPERTS"))
DOCUMENTS_MEMBER_MAX_NOTEBOOKS = int(_env("DOCUMENTS_MEMBER_MAX_NOTEBOOKS"))
# «My documents» of each person in each project (docs/design/documents.md, 2.5): their room, inside that of the
# project and apart from that of their experts, and the days since the last use after which a document goes.
DOCUMENTS_MY_DOCUMENTS_MB = int(_env("DOCUMENTS_MY_DOCUMENTS_MB"))
DOCUMENTS_MY_DOCUMENTS_DAYS = int(_env("DOCUMENTS_MY_DOCUMENTS_DAYS"))
# A conversation with an expert or a notebook, which its person opens in any device: the days since its last message after which it goes.
DOCUMENTS_CONVERSATION_DAYS = int(_env("DOCUMENTS_CONVERSATION_DAYS"))


# Retention (docs/design/documents.md), in days: technical log of the anonymous access.
DOCUMENTS_ANONYMOUS_LOG_DAYS = int(_env("DOCUMENTS_ANONYMOUS_LOG_DAYS"))
DOCUMENTS_QUESTION_LOG_DAYS = int(_env("DOCUMENTS_QUESTION_LOG_DAYS"))
# What Crossref and OpenAlex said of a work (docs/design/documents-service.md, 8), and what they did not find.
DOCUMENTS_DOI_CACHE_DAYS = int(_env("DOCUMENTS_DOI_CACHE_DAYS"))
DOCUMENTS_DOI_MISS_DAYS = int(_env("DOCUMENTS_DOI_MISS_DAYS"))

# What it shares with the platform, which there has its own (portal/jobs/conf.py and portal/config/settings.py, over these): the size
# of a file, the batches of «Documents», the pieces of a voice, and the window of the chat. Here, the same by default, for where
# there is nothing else: the service alone, or on another platform (platform-adapter/).
FILE_MAX_BYTES = int(os.environ.get("FILE_MAX_MB") or 2048) * 1024 * 1024
JOBS_SPEECH_PART_CHARACTERS = int(os.environ.get("JOBS_SPEECH_PART_CHARACTERS") or 3000)
JOBS_DOCUMENTS_MAX_FILES = int(os.environ.get("JOBS_DOCUMENTS_MAX_FILES") or 100)
JOBS_DOCUMENTS_MAX_PAGES = int(os.environ.get("JOBS_DOCUMENTS_MAX_PAGES") or 3000)
JOBS_DOCUMENTS_MAX_DOC_PAGES = int(os.environ.get("JOBS_DOCUMENTS_MAX_DOC_PAGES") or 500)
JOBS_DOCUMENTS_PART_PAGES = int(os.environ.get("JOBS_DOCUMENTS_PART_PAGES") or 30)
JOBS_DOCUMENTS_AI_MAX_CHARS = int(os.environ.get("JOBS_DOCUMENTS_AI_MAX_CHARS") or 60000)
JOBS_DOCUMENTS_AI_MODEL = os.environ.get("JOBS_DOCUMENTS_AI_MODEL") or _alone_defaults()["chat"]
# Whether there is what reads the references of an article (GROBID): without it, nobody is offered them.
JOBS_DOCUMENTS_REFERENCES = True
JOBS_DOCUMENTS_GROBID_VERSION = os.environ.get("GROBID_VERSION") or "0.9.1-crf"
JOBS_DOCUMENTS_DOI_MAILTO = os.environ.get("JOBS_DOCUMENTS_DOI_MAILTO", "")
JOBS_DOCUMENTS_DOI_RATE = float(os.environ.get("JOBS_DOCUMENTS_DOI_RATE") or 1)
# Without a catalog of the models, what is given: their context, «model:tokens,…», and those that see images, «model,…».
CHAT_PROCESSOR_CONTEXTS = {name.strip(): int(size) for name, _, size in (
    item.partition(":") for item in os.environ.get("CHAT_PROCESSOR_CONTEXTS", "").split(",") if item.strip())}
CHAT_PROCESSOR_VISION = {name.strip() for name in os.environ.get("CHAT_PROCESSOR_VISION", "").split(",") if name.strip()}
CHAT_PROCESSOR_ANSWER_RESERVE = int(os.environ.get("CHAT_PROCESSOR_ANSWER_RESERVE") or 4000)
CHAT_PROCESSOR_SCANNED_PAGE_TOKENS = int(os.environ.get("CHAT_PROCESSOR_SCANNED_PAGE_TOKENS") or 700)
CHAT_PROCESSOR_LATEX_FACTOR = float(os.environ.get("CHAT_PROCESSOR_LATEX_FACTOR") or 1.25)
CHAT_PROCESSOR_SECONDS_PER_PAGE = float(os.environ.get("CHAT_PROCESSOR_SECONDS_PER_PAGE") or 8.5)
CHAT_PROCESSOR_NOW_MINUTES = float(os.environ.get("CHAT_PROCESSOR_NOW_MINUTES") or 5)
