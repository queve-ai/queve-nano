"""The pages of the container in a browser, the whole path of a person: scripts/test.sh quick adapter builds them and says where
they are (SERVICES_TEST_FRAME, SERVICES_TEST_PAGE, SERVICES_TEST_HELLO and SERVICES_TEST_MEDIA). With SERVICES_TEST_SHOTS, a folder, it leaves what is seen there."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright

from behind import KEY, SUBJECT, model
from people import KEY_OF_OTHER, KEY_PERSONAL, People, container, environ_of, files_of, start
from running import PERSON_KEY, UPSTREAM_KEY, serving
from test_container import free_port
from test_media import Place, executor  # noqa: F401 - a fixture

BUILT = [Path(os.environ[name]) for name in ("SERVICES_TEST_FRAME", "SERVICES_TEST_PAGE", "SERVICES_TEST_HELLO") if os.environ.get(name)]
MEDIA = os.environ.get("SERVICES_TEST_MEDIA", "")
pytestmark = pytest.mark.skipif(len(BUILT) != 3 or not MEDIA, reason="without the pages built (scripts/test.sh quick adapter)")
# As the browsers of the other tests (tests/e2e/conftest.py): Docker changes the addresses of this machine.
CHROMIUM = ["--disable-http2"]


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    return files_of(tmp_path_factory.mktemp("files"), *BUILT, media=Path(MEDIA))


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=CHROMIUM)
        page = browser.new_page(locale="es-ES")
        wrong: list[str] = []
        page.on("pageerror", lambda e: wrong.append(str(e)))
        page.on("console", lambda m: wrong.append(m.text) if "Content Security Policy" in m.text else None)
        yield page
        browser.close()
        assert not wrong


def shot(page: Page, name: str) -> None:
    if folder := os.environ.get("SERVICES_TEST_SHOTS"):
        for width, wide in ((1280, "wide"), (390, "narrow")):
            page.set_viewport_size({"width": width, "height": 800})
            page.screenshot(path=f"{folder}/{name}-{wide}.png", full_page=True, animations="disabled")
        page.set_viewport_size({"width": 1280, "height": 720})
    # Nothing is wider than the narrowest screen.
    page.set_viewport_size({"width": 320, "height": 720})
    assert page.evaluate("document.documentElement.scrollWidth") <= 320, name
    page.set_viewport_size({"width": 1280, "height": 720})


def spent(people: People) -> tuple[str, str]:
    """The last request to a model: the page may ask what models there are at the same time."""
    return [asked for asked in people.asked if asked[0].startswith("/v1/")][-1]


def give(page: Page, key: str) -> None:
    page.get_by_label("Clave del proyecto").fill(key)
    page.get_by_role("button", name="Añadir").click()


def test_a_person_uses_a_service_and_one_of_their_projects_pays(files, page, tmp_path):
    people, port = People(), free_port()
    with serving(people) as people.url, container(tmp_path, people, port, files) as url:
        # From a page inside, to Keycloak and back.
        page.goto(url)
        expect(page.get_by_role("heading", name="Entrar")).to_be_visible()
        shot(page, "1-sign-in")
        page.get_by_role("link", name="Entrar").click()
        page.get_by_role("link", name="Soy Eva").click()
        expect(page.get_by_role("heading", name="Tus proyectos")).to_be_visible()
        expect(page.get_by_text("Eva Ruiz")).to_be_visible()
        expect(page.get_by_text("Todavía no has añadido ninguno.")).to_be_visible()

        give(page, KEY_OF_OTHER)
        expect(page.get_by_role("status")).to_contain_text("Esa clave es de otra persona")
        expect(page.get_by_label("Clave del proyecto")).to_have_value("")
        for key, name in ((KEY, "Humanidades"), (KEY_PERSONAL, "Proyecto personal")):
            give(page, key)
            expect(page.get_by_role("status")).to_contain_text(f"Se ha añadido «{name}»")
        shot(page, "2-projects")

        page.get_by_role("link", name="Humanidades").click()
        expect(page.get_by_role("heading", name="Servicios IA")).to_be_visible()
        expect(page.get_by_text("Solo por API")).to_be_visible()
        shot(page, "3-services")
        page.get_by_role("link", name="Resumir").click()

        # The page of the service, as it is in queve, and the project that pays.
        page.get_by_label("Texto").fill("Un texto que resumir.")
        page.get_by_role("button", name="Resumir ahora").click()
        expect(page.get_by_text("Hola, Eva")).to_be_visible()
        assert spent(people) == ("/v1/chat/completions", KEY)
        shot(page, "4-summary")
        page.get_by_label("Proyecto que paga").select_option("Proyecto personal")
        page.get_by_label("Texto").fill("Otro texto.")
        page.get_by_role("button", name="Resumir ahora").click()
        expect(page.get_by_text("Hola, Eva")).to_be_visible()
        assert spent(people) == ("/v1/chat/completions", KEY_PERSONAL)

        # A key that LiteLLM no longer takes is forgotten, and it is said; the other one, its owner takes it away.
        del people.keys[KEY]
        page.goto(url)
        expect(page.get_by_text("La clave de «Humanidades» ya no vale")).to_be_visible()
        page.get_by_role("button", name="Quitar la clave de Proyecto personal").click()
        expect(page.get_by_text("Todavía no has añadido ninguno.")).to_be_visible()
        shot(page, "5-gone")

        page.get_by_role("button", name="Salir").click()
        expect(page.get_by_role("heading", name="Entrar")).to_be_visible()


@pytest.fixture
def nano(files, tmp_path):
    """The container that queve-nano has registered, and what is behind it."""
    people, port = People(), free_port()
    with serving(people) as people.url, \
            container(tmp_path, people, port, files, ADAPTER_APPLICATIONS_URL=f"{people.url}/applications") as url:
        yield people, url


def enter(page: Page, address: str) -> None:
    page.goto(address)
    page.get_by_role("link", name="Entrar").click()
    page.get_by_role("link", name="Soy Eva").click()


def summarise(page: Page) -> None:
    page.get_by_label("Texto").fill("Un texto que resumir.")
    page.get_by_role("button", name="Resumir ahora").click()


def paid(people: People) -> str:
    return people.keys[people.asked[-1][1]]["team_id"]


def test_the_projects_come_with_the_person(nano, page):
    people, url = nano
    people.project("humanities", "Humanidades", SUBJECT, limit=1000.0, limit_remaining=250.5, limit_reset="2027-01-04T12:00:00Z")
    people.project("personal-eva", "eva@example.org", SUBJECT, personal=True)
    people.project("clinic", "Clínica", SUBJECT, trusted_nodes=True)
    enter(page, url)
    expect(page.get_by_role("heading", name="Tus proyectos")).to_be_visible()
    expect(page.get_by_label("Clave del proyecto")).to_have_count(0)            # nothing to paste
    expect(page.get_by_text("Quedan 250,5 de 1000 créditos hasta el 4 de enero")).to_be_visible()
    expect(page.get_by_role("link", name="Clínica")).to_have_count(0)
    expect(page.get_by_text("El proyecto es confidencial")).to_be_visible()
    shot(page, "7-projects-of-nano")
    page.get_by_role("link", name="Humanidades").click()
    page.get_by_role("link", name="Resumir").click()
    summarise(page)
    expect(page.get_by_text("Hola, Eva")).to_be_visible()
    assert paid(people) == "humanities"
    shot(page, "8-summary-and-limit")
    page.get_by_label("Proyecto que paga").select_option("Proyecto personal")
    summarise(page)
    expect(page.get_by_text("Hola, Eva")).to_be_visible()
    assert paid(people) == "personal-eva"
    # A project that does not allow the model says it before anybody writes anything.
    people.projects[1]["models"] = []
    page.get_by_role("link", name="Servicios IA", exact=True).click()
    expect(page.get_by_text("«Proyecto personal» no permite usar «llm»").first).to_be_visible()
    expect(page.get_by_role("link", name="Resumir")).to_have_count(0)
    shot(page, "9-without-the-model")


def test_a_person_chooses_the_model_and_sees_what_each_one_is(nano, page):
    people, url = nano
    people.models = [model("vectors", "embedding"), model("tiny", context_length=1000), model("mystery", None),
                     model("llm", description="Rápido, para lo de cada día", context_length=32768, reasoning=False, tools=True,
                           architecture={"input_modalities": ["text", "image"]},
                           pricing=[{"for": "input", "credits": 0.2, "per": 1000000, "unit": "token"}])]
    people.project("humanities", "Humanidades", SUBJECT)
    enter(page, url)
    page.get_by_role("link", name="Resumir").click()
    chooser = page.get_by_label("Modelo", exact=True)
    expect(chooser.locator("option")).to_have_text(["llm", "mystery (no se sabe de qué tipo es)"])
    expect(chooser).to_have_accessible_description(re.compile(
        r"Rápido.*32\.768 tokens de contexto.*0,2 créditos por 1\.000\.000 de tokens de entrada", re.S))
    shot(page, "model")
    chooser.select_option("mystery")
    expect(chooser).to_have_accessible_description(re.compile("No se sabe de qué tipo es, su contexto"))
    summarise(page)
    expect(page.get_by_text("Hola, Eva")).to_be_visible()
    assert people.spent_on[-1] == "mystery"


def test_with_one_project_nobody_chooses(nano, page):
    people, url = nano
    people.project("personal-eva", "eva@example.org", SUBJECT, personal=True)
    page.clock.install()
    enter(page, url)
    expect(page.get_by_role("heading", name="Servicios IA")).to_be_visible()    # already in it
    expect(page.get_by_text("Proyecto que paga: Proyecto personal")).to_be_visible()
    expect(page.get_by_role("combobox", name="Proyecto que paga")).to_have_count(0)
    expect(page.get_by_role("link", name="Tus proyectos")).to_have_count(0)
    shot(page, "10-only-one")
    # The sign-in ends while she writes: when the page needs another token it is said, and what she wrote is still there.
    page.get_by_role("link", name="Resumir").click()
    page.get_by_label("Texto").fill("Un texto largo que he escrito.")
    page.wait_for_load_state("networkidle")
    people.access.clear()
    people.refresh.clear()
    page.clock.fast_forward("05:00")
    page.get_by_role("button", name="Resumir ahora").click()
    expect(page.get_by_text("Tu sesión ha terminado. Copia")).to_be_visible()
    expect(page.get_by_label("Texto")).to_have_value("Un texto largo que he escrito.")
    shot(page, "11-ended")
    page.get_by_role("button", name="Entrar").click()
    page.get_by_role("link", name="Entrar").click()
    page.get_by_role("link", name="Soy Eva").click()
    expect(page.get_by_label("Texto")).to_be_visible()                          # the same page
    # Without any project, it is said.
    people.projects.clear()
    page.goto(url)
    expect(page.get_by_text("No tienes ningún proyecto con el que pagar aquí")).to_be_visible()


def test_a_page_with_its_project_fixed(nano, page):
    people, url = nano
    people.project("personal-eva", "eva@example.org", SUBJECT, personal=True)
    fixed = people.project("humanities", "Humanidades", SUBJECT)
    enter(page, f"{url}/p/{fixed['uid']}/summary-page/?fixed")
    expect(page.get_by_text("Proyecto que paga: Humanidades")).to_be_visible()  # through the sign-in, too
    expect(page.get_by_role("combobox", name="Proyecto que paga")).to_have_count(0)
    expect(page.get_by_text("Proyecto personal")).to_have_count(0)
    summarise(page)
    expect(page.get_by_text("Hola, Eva")).to_be_visible()
    assert paid(people) == "humanities"
    shot(page, "12-fixed")
    for name in ("Servicios IA", "Resumir", "Servicios IA: inicio"):  # nothing leaves it
        page.get_by_role("link", name=name, exact=name.startswith("Serv")).first.click()
        expect(page).to_have_url(re.compile(rf"/p/{fixed['uid']}/.*\?fixed="))
        expect(page.get_by_text("Proyecto que paga: Humanidades")).to_be_visible()
    # She leaves it, or it is made again with the same name: nobody else pays, though she has another one.
    fixed["uid"], paying = "made-again", len(people.asked)
    page.reload()
    expect(page.get_by_text("No se ha usado ningún otro")).to_be_visible()
    expect(page.get_by_text("Proyecto que paga")).to_have_count(0)
    assert not [path for path, _ in people.asked[paying:] if path.startswith("/v1/")]
    shot(page, "13-fixed-and-gone")


def test_a_job_is_ordered_followed_and_cancelled(files, page, tmp_path):
    people, port = People(), free_port()
    with serving(people) as people.url, container(tmp_path, people, port, files, ADAPTER_APPLICATIONS_URL=f"{people.url}/applications",
                                                  QUEVE_SERVICES="summary_page,hello") as url:
        people.project("humanities", "Humanidades", SUBJECT)
        enter(page, url)
        page.get_by_role("link", name="Resumir").click()
        expect(page.get_by_text("Todavía no has encargado ninguno.")).to_be_visible()      # and no error
        page.get_by_label("Texto").fill("Un texto largo que resumir. " * 300)
        page.get_by_role("button", name="Encargar en la cola").click()
        expect(page.get_by_role("status")).to_contain_text("Encargado: «")
        shot(page, "14-ordered")
        # Its page, where it is seen to end and its result is taken, and that of all of them.
        page.locator(".summary-jobs a").click()
        expect(page.locator(".badge")).to_have_text("Terminado", timeout=20_000)
        with page.expect_download() as taken:
            page.get_by_role("link", name="Resumen", exact=True).click()
        assert Path(taken.value.path()).read_text() == "Hola, Eva\n\nHola, Eva"      # it was long: two pieces
        assert paid(people) == "humanities"
        shot(page, "15-job-done")
        page.reload()
        expect(page.locator(".badge")).to_have_text("Terminado")
        # Another one, cancelled while its model answers.
        people.takes = 4
        page.get_by_role("link", name="Servicios IA", exact=True).click()
        page.get_by_role("link", name="Resumir").click()
        page.get_by_label("Texto").fill("Otro texto largo. " * 500)
        page.get_by_role("button", name="Encargar en la cola").click()
        expect(page.locator(".summary-jobs a")).to_have_count(2)
        page.locator(".summary-jobs a").first.click()
        expect(page.get_by_role("button", name="Cancelar el trabajo")).to_be_visible()
        shot(page, "16-job-running")
        page.get_by_role("button", name="Cancelar el trabajo").click()
        expect(page.get_by_role("status")).to_contain_text("Se ha cancelado")
        page.get_by_role("link", name="Trabajos", exact=True).first.click()
        expect(page.locator(".service-buttons li")).to_have_count(2)
        expect(page.locator(".service-buttons li").first).to_contain_text("Cancelado")
        shot(page, "17-jobs")
        # The example of queve, with its own table.
        people.takes = 0
        page.get_by_role("link", name="Servicios IA", exact=True).click()
        page.get_by_role("link", name="Saludos").click()
        page.get_by_label("¿A quién saludo?").fill("Ana")
        page.get_by_role("button", name="Saludar").click()
        expect(page.locator(".hello-list")).to_contain_text("Hola, Eva")
        shot(page, "18-hello")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="it needs ffmpeg")
def test_an_image_a_voice_and_a_video(files, page, tmp_path, executor):  # noqa: F811 - the fixture
    place = Place(tmp_path, executor, files)
    try:
        place.people.project("humanities", "Humanidades", SUBJECT)
        enter(page, place.url)
        shot(page, "19-services-of-media")
        page.get_by_role("link", name="Imágenes").click()
        expect(page.get_by_text("sale sin ninguna marca")).to_be_visible()
        later = page.get_by_text("Si en 7 días no lo ha tenido, el encargo falla")
        page.get_by_label("Instrucción").fill("Un faro\nUn puerto")                      # a batch
        expect(later).to_be_visible()
        page.get_by_label("Instrucción").fill("Un faro")
        page.get_by_label("Cantidad").select_option("3")
        expect(later).to_have_count(0)
        page.get_by_role("button", name="Generar").click()
        expect(page.get_by_text("si no, lo tendrás en «Trabajos»")).to_be_visible()
        expect(page.get_by_role("img", name="Imagen generada 1")).to_be_visible(timeout=30_000)
        shot(page, "20-image")
        page.get_by_role("link", name="«Trabajos»").click()
        third = page.get_by_role("img", name="Imagen 3 de 3")
        expect(third).to_be_visible()
        loaded = "[...document.querySelectorAll('.job-images img')].every((image) => image.naturalWidth === 64)"
        for _ in range(50):                 # the policy of the page does not let it wait for a function
            if page.evaluate(loaded):
                break
            page.wait_for_timeout(100)
        assert page.evaluate(loaded)
        shot(page, "20b-images-of-a-job")
        page.once("dialog", lambda asked: asked.accept())
        page.get_by_role("button", name="Borrar el trabajo").click()
        expect(page.get_by_text("Todavía no has encargado ninguno.")).to_be_visible()
        page.get_by_role("link", name="Servicios IA", exact=True).click()
        page.get_by_role("link", name="Locución").click()
        page.get_by_label("Texto", exact=False).first.fill("El plazo acaba el 3 de mayo.")
        page.get_by_role("button", name="Generar").click()
        expect(page.locator(".result audio")).to_be_visible(timeout=30_000)
        shot(page, "21-voice")
        page.get_by_role("link", name="Servicios IA", exact=True).click()
        page.get_by_role("link", name="Generación de vídeo").click()
        expect(later).to_be_visible()
        page.get_by_label("Descripción del vídeo").fill("Un faro en la niebla")
        shot(page, "22-video")
        page.get_by_role("button", name="Generar cuando se pueda").click()
        expect(page.get_by_text("Puedes salir de la página: lo tendrás en «Trabajos».")).to_be_visible()
        assert not re.search("crédito|límite de 5 horas|[Aa]visa(re)?mos", page.locator("main").inner_text())
        page.get_by_role("link", name="Trabajos", exact=True).first.click()
        page.locator(".service-buttons a").first.click()
        expect(page.locator(".badge")).to_have_text("Terminado", timeout=40_000)
        clip = page.locator("video.job-preview")
        clip.evaluate("clip => clip.play()")                    # the browser opens it with its address alone
        assert clip.evaluate("clip => clip.videoWidth") == 832
        shot(page, "23-video-done")
        with page.expect_download() as taken:
            page.get_by_role("link", name="MP4").click()
        assert Path(taken.value.path()).stat().st_size > 1000
    finally:
        place.close()


def test_the_only_person_enters_with_their_key(files, page, tmp_path):
    people, port = People(), free_port()
    with serving(people) as people.url:
        people.keys[UPSTREAM_KEY] = {}
        with start(tmp_path, environ_of(tmp_path, people.url, files, SERVICES_URL=f"http://127.0.0.1:{port}", PORT=str(port))) as url:
            page.goto(url)
            page.get_by_label("Contraseña").fill("sk-another")
            page.get_by_role("button", name="Entrar").click()
            expect(page.get_by_role("alert")).to_contain_text("Esa contraseña no vale")
            shot(page, "6-password")
            page.get_by_label("Contraseña").fill(PERSON_KEY)
            page.get_by_role("button", name="Entrar").click()
            page.get_by_role("link", name="Resumir").click()         # without a list of projects: there is only one
            page.get_by_label("Texto").fill("Un texto.")
            page.get_by_role("button", name="Resumir ahora").click()
            expect(page.get_by_text("Hola, Eva")).to_be_visible()
