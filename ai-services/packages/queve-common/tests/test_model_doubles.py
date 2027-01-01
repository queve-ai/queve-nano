"""The doubles of the model engines (queve_common.model_doubles): what the tests and the probes of queve need of an
answer with sense (what the end-to-end tests check), the load that their metrics say, and the
speech that the transcription reads back after queve has converted it, cut it and joined it. Their contract, the same
as that of the real engines: the tests of gpu-services/vllm, llamacpp and speech (scripts/test.sh quick gpu)."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time

import httpx
import pytest

from queve_common.model_doubles import audio, chat, running, vectors

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="the double of the speech uses ffmpeg")


@pytest.fixture
def vllm():
    yield from running("vllm", served_name="llm-chat", parallel=2, token_seconds=0.02, priorities=True)


@pytest.fixture
def pooling():
    yield from running("vllm", served_name="embedding", runner="pooling")


@pytest.fixture
def llamacpp():
    yield from running("llamacpp", served_name="trial-8b-preview", parallel=1, token_seconds=0.02)


@pytest.fixture
def speaches():
    yield from running("speaches")


def post(engine, path, **kw) -> httpx.Response:
    url, key = engine
    return httpx.post(f"{url}{path}", headers={"Authorization": f"Bearer {key}"}, timeout=60, **kw)


def ask(engine, content: str, model="llm-chat", **extra) -> dict:
    answer = post(engine, "/v1/chat/completions",
                  json={"model": model, "messages": [{"role": "user", "content": content}], **extra})
    assert answer.status_code == 200, answer.text
    return answer.json()


# -- What the LLMs answer ---------------------------------------------------------------------------------------------

def test_the_probes_get_their_word(vllm):
    """probes/probes.py and the probe of the chat in the browser: "ok" in the answer."""
    assert ask(vllm, "Responde solo con la palabra OK.")["choices"][0]["message"]["content"] == "OK"


def test_the_title_of_a_conversation_of_the_chat_is_a_title():
    """LibreChat asks for it in English, with the conversation under it; its list shows the answer."""
    asked = "Provide a concise, 5-word-or-less title for the conversation, using title case conventions.\nUser: /uso"
    assert chat.answer({"messages": [{"role": "user", "content": asked}]}).content == "Conversación de prueba"


def test_an_answer_with_the_words_of_the_question_and_its_usage(vllm):
    answer = ask(vllm, "Explica qué es una cola de prioridad " + "larga " * 400)
    text = answer["choices"][0]["message"]["content"]
    assert text.startswith("Respuesta simulada: Explica qué es una cola de prioridad")
    # Four characters a token, as a tokenizer: the quotas of the tests are reached after as many requests.
    assert 2600 / 4 - 50 < answer["usage"]["prompt_tokens"] < 2600 / 4 + 50
    assert answer["usage"]["completion_tokens"] == len(chat.PIECE.findall(text))


def test_the_fragments_of_an_expert_are_quoted_and_cited():
    """The probe of the experts asks for a keyword that is only in the fragment that the model receives."""
    body = {"messages": [
        {"role": "system", "content": "Eres el experto."},
        {"role": "system", "content": "Fragmentos de los documentos:\n\n[1] Guía · página 2\nLa palabra clave de las "
                                      "sondas es ZORVALINDA-7Q.\n\n---\n\n[2] Otra\nNada."},
        {"role": "user", "content": "¿Cuál es la palabra clave de las sondas?"}]}
    text = chat.answer(body).content
    assert "ZORVALINDA-7Q" in text and text.endswith("[1]") and "Nada" not in text


AGENT = ('Answer with JSON: {"respuesta": "... [1] ...", "fuentes": [{"n": 1, "apartado": "art-23", "inicio": '
         '"first words of the sentence"}]}')


def test_the_agent_of_an_expert_gets_its_json_with_the_source_of_the_first_passage():
    """The agent of the experts (services/documents/agent.py) reads what its search found and answers with the JSON
    that it asks for, citing the first passage by its section; under the threshold, that it is not there."""
    def after(found: str, question: str = "¿Qué hace el protocolo TCP?") -> dict:
        return json.loads(chat.answer({"messages": [
            {"role": "system", "content": AGENT}, {"role": "user", "content": question},
            {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function",
                                                  "function": {"name": "search", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": found}]}).content)

    answer = after("[document 2 · id tcp · TCP · page 3]\nEl protocolo TCP ofrece entrega fiable y control de "
                   "congestión.\n\n---\n\n[document 2 · id udp · UDP]\nUDP no garantiza la entrega.")
    assert answer["respuesta"].endswith("[1]") and "entrega fiable" in answer["respuesta"]
    assert answer["fuentes"] == [{"n": 1, "documento": "2", "apartado": "tcp", "inicio": "El protocolo TCP ofrece"}]
    assert after("[id art-1 · Objeto]\nRegula el TFG.", "¿Qué regula el TFG?")["fuentes"][0] == {"n": 1, "apartado": "art-1",
                                                                         "inicio": "Regula el TFG."}
    nothing = after("Low confidence for 'horario': the best passages found.\n\n[id tcp · TCP]\nEl protocolo TCP.")
    assert nothing == {"respuesta": "No consta en los documentos.", "fuentes": []}
    # A passage that does not answer the question, although it is above the threshold of the agent (-2, under which
    # the scores of the double of the reranker never go): it reads it and says that it is not there.
    answer = chat.answer({"messages": [
        {"role": "system", "content": AGENT}, {"role": "user", "content": "¿Cuál es el horario de la cafetería?\n\nOjo."},
        {"role": "tool", "content": "[id tcp · TCP]\nEl protocolo TCP controla la congestión con una ventana."}]})
    assert json.loads(answer.content)["fuentes"] == []


def test_the_review_of_video_and_music_accepts():
    body = {"messages": [{"role": "system", "content": "Revisas encargos de generación de vídeo y de música de …"},
                         {"role": "user", "content": "Tipo: vídeo\nEncargo: [fail:nan]"}],
            "response_format": {"type": "json_object"}}
    verdict = json.loads(chat.answer(body).content)
    assert verdict["permitido"] is True and verdict["musica"]


def test_a_json_of_its_schema():
    """The notebooks (services/documents/notebook_prompts.py): three questions, at least three cards."""
    schema = {"type": "object", "required": ["title", "summary", "questions"], "additionalProperties": False,
              "properties": {"title": {"type": "string"}, "summary": {"type": "string"},
                             "questions": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}},
                             "cards": {"type": "array", "minItems": 3, "items": {"$ref": "#/$defs/card"}},
                             "speaker": {"enum": ["A", "B"]}, "n": {"type": "integer", "minimum": 2}},
              "$defs": {"card": {"type": "object", "properties": {"front": {"type": "string"},
                                                                    "back": {"type": "string"}}}}}
    body = {"messages": [{"role": "user", "content": "Materiales sobre redes"}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "overview", "schema": schema}}}
    value = json.loads(chat.answer(body).content)
    assert len(value["questions"]) == 3 and all(q for q in value["questions"]) and value["summary"]
    assert len(value["cards"]) == 3 and value["cards"][0]["front"] and value["speaker"] == "A" and value["n"] == 2


def test_tools_only_when_it_is_asked_to_call_one(vllm):
    """A small model answers the chat with its tools in plain text; a call only when tool_choice says it."""
    tools = [{"type": "function", "function": {"name": "file_search", "parameters": {
        "type": "object", "required": ["query"], "properties": {"query": {"type": "string"}, "n": {"type": "integer"}}}}}]
    plain = ask(vllm, "Busca en mis ficheros", tools=tools)["choices"][0]
    assert plain["finish_reason"] == "stop" and plain["message"]["content"]
    forced = ask(vllm, "Busca en mis ficheros", tools=tools, tool_choice="required")["choices"][0]
    call = forced["message"]["tool_calls"][0]
    assert forced["finish_reason"] == "tool_calls" and call["function"]["name"] == "file_search"
    assert set(json.loads(call["function"]["arguments"])) == {"query"}
    after = chat.answer({"messages": [{"role": "user", "content": "Busca"},
                                      {"role": "assistant", "tool_calls": [call]},
                                      {"role": "tool", "content": "El girasol florece en verano."}]})
    assert "girasol" in after.content


def test_in_streaming_with_its_usage_at_the_end(vllm):
    url, key = vllm
    with httpx.stream("POST", f"{url}/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, json={
            "model": "llm-chat", "stream": True, "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": "Hola, ¿qué tal estás hoy?"}]}) as answer:
        lines = [line[6:] for line in answer.iter_lines() if line.startswith("data: ")]
    assert lines[-1] == "[DONE]"
    chunks = [json.loads(line) for line in lines[:-1]]
    pieces = [c["choices"][0]["delta"].get("content") for c in chunks if c["choices"]]
    assert len([p for p in pieces if p]) > 1 and chunks[-1]["usage"]["completion_tokens"] > 1


def test_ignore_eos_writes_every_token_and_takes_its_time(vllm):
    """The tests of the admission queue hold the slots of the model with long answers."""
    started = time.monotonic()
    answer = ask(vllm, "Cuenta de uno en uno.", max_tokens=50, ignore_eos=True)
    assert answer["usage"]["completion_tokens"] == 50 and answer["choices"][0]["finish_reason"] == "length"
    assert time.monotonic() - started >= 50 * 0.02


@pytest.fixture
def thinking():
    yield from running("vllm", served_name="llm-chat", reasoning=200)


def test_a_model_that_reasons_spends_its_tokens_unless_it_is_asked_not_to(thinking):
    """A model that reasons (Qwen) writes its reasoning before the answer, within the same max_tokens: with a low one,
    the answer comes cut (finish_reason length) and empty; asked not to reason (chat_template_kwargs, as Qwen), it is
    whole (docs/design/notebooks.md, 8.4)."""
    schema = {"type": "object", "required": ["title"], "properties": {"title": {"type": "string"}}}
    form = {"type": "json_schema", "json_schema": {"name": "x", "schema": schema}}
    cut = ask(thinking, "Un título.", max_tokens=150, response_format=form)
    choice = cut["choices"][0]
    assert choice["finish_reason"] == "length" and not choice["message"]["content"]
    assert choice["message"]["reasoning"] and cut["usage"]["completion_tokens"] == 150
    whole = ask(thinking, "Un título.", max_tokens=150, response_format=form,
                chat_template_kwargs={"enable_thinking": False})
    choice = whole["choices"][0]
    assert choice["finish_reason"] == "stop" and json.loads(choice["message"]["content"])["title"]
    assert not choice["message"]["reasoning"]
    # With room for both, it reasons and answers.
    roomy = ask(thinking, "Un título.", max_tokens=1000, response_format=form)["choices"][0]
    assert roomy["finish_reason"] == "stop" and json.loads(roomy["message"]["content"])["title"]
    # In streaming, its reasoning apart (reasoning_content of llama.cpp, reasoning of vLLM), before the text.
    with httpx.stream("POST", f"{thinking[0]}/v1/chat/completions", headers={"Authorization": f"Bearer {thinking[1]}"},
                      json={"model": "llm-chat", "messages": [{"role": "user", "content": "Hola"}], "stream": True,
                            "max_tokens": 100}, timeout=60) as r:
        deltas = [json.loads(line[5:])["choices"][0]["delta"] for line in r.iter_lines()
                  if line.startswith("data:") and "[DONE]" not in line and '"choices":[]' not in line]
    assert any(d.get("reasoning") for d in deltas) and not any(d.get("content") for d in deltas)


def test_a_model_that_does_not_reason_does_it_for_a_request_that_asks_for_it(vllm):
    said = {asked: ask(vllm, "Hola", max_tokens=64, chat_template_kwargs={"enable_thinking": asked})["choices"][0]
            for asked in (True, False)}
    assert said[True]["message"]["reasoning"] and said[True]["message"]["content"]
    assert not said[False]["message"].get("reasoning") and said[False]["message"]["content"]


def completion(engine, model="llm-chat", **extra) -> httpx.Response:
    return post(engine, "/v1/completions", json={"model": model, "prompt": "Responde solo con la palabra OK.",
                                                 "max_tokens": 8, **extra})


def stream_of(engine, path: str, body: dict) -> list[dict]:
    url, key = engine
    with httpx.stream("POST", f"{url}{path}", headers={"Authorization": f"Bearer {key}"}, json=body,
                      timeout=60) as answer:
        lines = [line[6:] for line in answer.iter_lines() if line.startswith("data: ")]
    assert lines[-1] == "[DONE]"
    return [json.loads(line) for line in lines[:-1]]


@pytest.mark.parametrize("engine", ["vllm", "llamacpp"])
def test_a_completion_of_the_old_format_with_its_usage(engine, request):
    """/v1/completions (docs/design/custom-services.md, 4.10.1): a prompt instead of messages, the text in
    choices[].text, and its usage, as vLLM and llama-server give it."""
    found = completion(request.getfixturevalue(engine))
    assert found.status_code == 200, found.text
    answer = found.json()
    assert answer["object"] == "text_completion" and answer["choices"][0]["text"] == "OK"
    assert answer["usage"]["prompt_tokens"] > 0 and answer["usage"]["completion_tokens"] > 0
    assert "message" not in answer["choices"][0]


def test_a_completion_in_a_stream_with_its_usage_at_the_end(vllm, llamacpp):
    """vLLM, a last chunk with the usage and no choices, only if asked (stream_options); llama-server, the usage always
    in the chunk of its finish_reason."""
    body = {"model": "llm-chat", "prompt": "Hola, ¿qué tal estás hoy?", "stream": True}
    chunks = stream_of(vllm, "/v1/completions", {**body, "stream_options": {"include_usage": True}})
    assert all(c["object"] == "text_completion" for c in chunks)
    assert len([c for c in chunks if c["choices"] and c["choices"][0]["text"]]) > 1
    assert chunks[-1]["choices"] == [] and chunks[-1]["usage"]["completion_tokens"] > 1
    assert not any("usage" in c for c in stream_of(vllm, "/v1/completions", body))
    chunks = stream_of(llamacpp, "/v1/completions", body)
    assert chunks[-1]["choices"][0]["finish_reason"] and chunks[-1]["usage"]["completion_tokens"] > 1


def test_what_does_not_write_has_no_completions(pooling):
    assert completion(pooling, model="embedding").status_code == 400


def test_vllm_says_its_load_and_honours_the_priorities(vllm):
    """Two slots: the third and the fourth request wait, and the one of lower priority value goes first."""
    order, threads = [], []

    def one(name, priority, tokens):
        ask(vllm, name, max_tokens=tokens, ignore_eos=True, priority=priority)
        order.append(name)

    for name, priority, tokens in (("a", 0, 40), ("b", 0, 40), ("late", 9, 2), ("soon", 1, 2)):
        threads.append(threading.Thread(target=one, args=(name, priority, tokens)))
        threads[-1].start()
        time.sleep(0.1)
    metrics = httpx.get(f"{vllm[0]}/metrics").text
    assert 'vllm:num_requests_running{engine="0",model_name="llm-chat"} 2.0' in metrics
    assert 'vllm:num_requests_waiting{engine="0",model_name="llm-chat"} 2.0' in metrics
    for t in threads:
        t.join()
    assert order.index("soon") < order.index("late")
    metrics = httpx.get(f"{vllm[0]}/metrics").text
    assert 'vllm:request_success_total{engine="0",model_name="llm-chat",finished_reason="length"} 4.0' in metrics


@pytest.fixture
def in_order():
    yield from running("vllm", served_name="llm-chat", priorities=False)


def test_a_vllm_without_priorities_refuses_one_and_none_reads_extra_body(in_order):
    """The protocol of vLLM 0.34.0: any priority but 0 is an error without --scheduling-policy priority, and a field that it does
    not know, as `extra_body` in the body itself, is ignored (OpenAIBaseModel, extra="allow")."""
    for given, status in (({"priority": 10}, 400), ({"priority": 0}, 200), ({"extra_body": {"priority": 10}}, 200)):
        for path, asked in (("chat/completions", {"messages": [{"role": "user", "content": "x"}]}), ("completions", {"prompt": "x"})):
            r = post(in_order, f"/v1/{path}", json={"model": "llm-chat", "max_tokens": 1, **asked, **given})
            assert r.status_code == status, (path, given)


def test_vllm_refuses_another_model_and_what_its_runner_does_not_serve(vllm, pooling):
    assert post(vllm, "/v1/chat/completions", json={"model": "other", "messages": [{"role": "user", "content": "x"}]}
                ).status_code == 404
    assert post(vllm, "/v1/embeddings", json={"model": "llm-chat", "input": "x"}).status_code == 400
    assert post(pooling, "/v1/chat/completions", json={"model": "embedding", "messages": [
        {"role": "user", "content": "x"}]}).status_code == 400
    assert httpx.post(f"{vllm[0]}/v1/chat/completions", json={"model": "llm-chat"}).json() == {"error": "Unauthorized"}


def test_llamacpp_defers_what_its_slots_do_not_take(llamacpp):
    """The deferred control on a server without priorities reads requests_deferred."""
    threads = [threading.Thread(target=ask, args=(llamacpp, "x"), kwargs={"model": "any", "max_tokens": 40,
                                                                          "ignore_eos": True}) for _ in range(3)]
    for t in threads:
        t.start()
    time.sleep(0.2)
    url, key = llamacpp
    assert httpx.get(f"{url}/metrics").status_code == 401
    metrics = httpx.get(f"{url}/metrics", headers={"Authorization": f"Bearer {key}"}).text
    assert "llamacpp:requests_processing 1\n" in metrics and "llamacpp:requests_deferred 2\n" in metrics
    for t in threads:
        t.join()


# -- Embeddings and reranker ------------------------------------------------------------------------------------------

def test_embeddings_of_384_dimensions_also_in_base64(pooling):
    data = post(pooling, "/v1/embeddings", json={"model": "embedding", "input": ["passage: Hola", "Adiós"]}).json()
    assert [len(d["embedding"]) for d in data["data"]] == [384, 384] and data["usage"]["prompt_tokens"] > 0
    encoded = post(pooling, "/v1/embeddings", json={"model": "embedding", "input": "Hola",
                                                    "encoding_format": "base64"}).json()["data"][0]["embedding"]
    assert vectors.encoded(data["data"][0]["embedding"], "base64") == encoded


@pytest.mark.parametrize(("query", "documents", "best"), [
    ("¿Cuál es la capital de Francia?", ["Me gusta el queso.", "París es la capital de Francia."], 1),
    ("opening hours", ["The lab opens from 9 to 21.", "Coffee is cheap."], 0),
])
def test_the_reranker_puts_first_the_document_with_the_words_of_the_query(pooling, query, documents, best):
    results = post(pooling, "/v1/rerank", json={"model": "embedding", "query": query, "documents": documents}
                   ).json()["results"]
    assert results[0]["index"] == best and results[0]["relevance_score"] > results[1]["relevance_score"]


def test_the_rerank_of_cohere_v2_only_in_vllm(pooling):
    """vLLM serves /v2/rerank as its /rerank (entrypoints/pooling/scoring/api_router.py); llama-server has only /rerank
    and /v1/rerank (tools/server/server.cpp): /v2/rerank is its 404 (docs/design/addresses.md, 5.1)."""
    body = {"model": "embedding", "query": "capital de Francia", "documents": ["queso", "París, capital de Francia"],
            "top_n": 1, "max_tokens_per_doc": 512}
    assert post(pooling, "/v2/rerank", json=body).json()["results"][0]["index"] == 1
    for found in running("llamacpp", served_name="reranker"):
        assert post(found, "/v2/rerank", json=body).status_code == 404
        assert post(found, "/v1/rerank", json=body).json()["results"][0]["index"] == 1


def test_a_question_that_the_documents_do_not_answer_is_below_the_threshold():
    """DOCUMENTS_RERANK_THRESHOLD (0.05): «No consta en los documentos»."""
    notes = "El protocolo TCP controla la congestión con una ventana que crece en el arranque lento."
    assert vectors.score("query: ¿Cuál es el horario de la cafetería de la facultad?", notes) < 0.05
    assert vectors.score("query: ¿Qué hace el control de congestión de TCP?", notes) > 0.3


def test_infinity_gives_the_raw_score_or_its_sigmoid():
    """The scale of the thresholds of the documents: under 0 (and under the -2 of the agent) without a word in common, and
    0 to 1 only for whoever asks for it (gpu-services/infinity/image/queve_infinity.py)."""
    body = {"model": "reranker", "query": "capital de Francia", "documents": ["queso", "París, capital de Francia"]}
    for found in running("infinity"):
        raw = post(found, "/v1/rerank", json=body).json()["results"]
        assert [r["index"] for r in raw] == [1, 0] and raw[1]["relevance_score"] < -2 and raw[0]["relevance_score"] > 1
        normal = post(found, "/v1/rerank", json={**body, "raw_scores": False}).json()["results"]
        assert normal[1]["relevance_score"] < 0.05 < normal[0]["relevance_score"] < 1


# -- The speech -------------------------------------------------------------------------------------------------------

@needs_ffmpeg
def test_what_it_says_is_read_back_after_mp3_and_a_cut(speaches, tmp_path):
    """As the transcription of queve: an MP3, made a FLAC of 16 kHz and cut at a silence (the worker)."""
    text = ("La universidad pone en marcha un servicio de inteligencia artificial. Los trabajos largos se encolan "
            "y se ejecutan de noche. Cada proyecto tiene su propia cuota del 6 %.")
    said = post(speaches, "/v1/audio/speech", json={"model": "speaches-ai/Kokoro-82M-v1.0-ONNX", "input": text,
                                                     "voice": "ef_dora", "response_format": "mp3"})
    assert said.headers["content-type"] == "audio/mpeg"
    (tmp_path / "a.mp3").write_bytes(said.content)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "a.mp3"), "-ac", "1", "-ar", "16000",
                    str(tmp_path / "a.flac")], check=True)
    whole = post(speaches, "/v1/audio/transcriptions", data={"model": "Systran/faster-whisper-tiny",
                                                             "response_format": "verbose_json"},
                 files={"file": ("a.flac", (tmp_path / "a.flac").read_bytes())}).json()
    assert whole["text"] == text and whole["segments"][0]["start"] == 0 and len(whole["segments"]) == 3
    assert abs(whole["duration"] - audio.transcribe(said.content)[1]) < 0.2
    cut = (whole["segments"][0]["end"] + whole["segments"][1]["start"]) / 2
    subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{cut:.3f}", "-i", str(tmp_path / "a.flac"),
                    str(tmp_path / "b.flac")], check=True)
    piece = post(speaches, "/v1/audio/transcriptions", data={"model": "Systran/faster-whisper-tiny"},
                 files={"file": ("b.flac", (tmp_path / "b.flac").read_bytes())}).json()
    assert piece["text"].startswith("Los trabajos largos") and piece["text"].endswith("del 6 %.")


@needs_ffmpeg
def test_another_audio_is_a_sentence_and_what_is_not_audio_is_refused(speaches):
    tone = audio.wav([int(8000 * __import__("math").sin(i / 5)) for i in range(16000)])
    answer = post(speaches, "/v1/audio/transcriptions", data={"model": "Systran/faster-whisper-tiny"},
                  files={"file": ("tone.wav", tone)})
    assert answer.json() == {"text": "[simulado] 1 segundos de audio."}
    assert post(speaches, "/v1/audio/transcriptions", data={"model": "Systran/faster-whisper-tiny"},
                files={"file": ("x.txt", b"no audio")}).status_code == 415


@needs_ffmpeg
@pytest.mark.parametrize("kind", ["flac", "wav", "opus", "aac", "pcm"])
def test_each_format_of_the_speech(speaches, kind):
    said = post(speaches, "/v1/audio/speech", json={"model": "speaches-ai/Kokoro-82M-v1.0-ONNX", "input": "Hola.",
                                                     "voice": "ef_dora", "response_format": kind})
    assert said.status_code == 200 and said.headers["content-type"] == audio.FORMATS[kind] and len(said.content) > 1000


@needs_ffmpeg
@pytest.mark.parametrize("kind", ["flac", "mp3", "opus"])
def test_the_speech_says_its_duration(kind, tmp_path):
    """services/media/executor (video.merge) asks ffprobe the duration of the narration in FLAC."""
    import subprocess

    path = tmp_path / f"speech.{kind}"
    path.write_bytes(audio.speak("El faro guía a los barcos en la noche y nunca se apaga.", kind))
    found = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True).stdout.strip()
    assert float(found) > 3


def test_the_reading_card_of_a_document():
    """services/documents/executor (documents.ai): an object with the keys that its instructions list."""
    import importlib.util
    from pathlib import Path

    prompts = Path(__file__).resolve().parents[3] / "services" / "documents" / "prompts.py"
    if not prompts.exists():
        pytest.skip("only in the repository")
    spec = importlib.util.spec_from_file_location("prompts_of_the_card", prompts)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    card = json.loads(chat.answer({"messages": [{"role": "system", "content": module.CARD},
                                                {"role": "user", "content": "# Un artículo\n\nTexto."}]}).content)
    assert set(card) == {key for key, _ in module.CARD_FIELDS} and card["metodo"] == {"valor": "No consta",
                                                                                       "pagina": None}


@pytest.mark.parametrize("engine", ["vllm", "llamacpp", "speaches"])
def test_a_refusal_leaves_the_connection_ready_for_the_next_request(engine, request):
    """The gateway keeps its connections: a request refused before its body was read (its route, its key) must not leave
    the body in the connection, where the next request of anybody would start with it (501 Unsupported method
    ('{"model":…}POST'), in the contract of 21/12/2026)."""
    url, key = request.getfixturevalue(engine)
    with httpx.Client(base_url=url, headers={"Authorization": f"Bearer {key}"}, timeout=60) as client:
        for path, headers in (("/v1/not-there", {}), ("/v1/audio/speech" if engine == "speaches" else "/v1/embeddings",
                                                       {"Authorization": "Bearer other"})):
            refused = client.post(path, headers=headers, json={"model": "x", "input": "Hola"})
            assert refused.status_code in (401, 403, 404), refused.text
            assert client.get("/v1/models").status_code == 200
