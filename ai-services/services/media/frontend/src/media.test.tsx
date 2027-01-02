// The page of a service of media in the shell (MediaPage.tsx): the form that the API describes (GET media/{kind}), what
// it costs before sending, and «Generar»: the call to the model that waits a little, with what it made or the job that
// will make it; many images, a batch; without deferred jobs, at once by the service; with the token of context of the person.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { apiError, json, serve } from "@queve/ui-kit/testing";
import { imagesZip } from "./ImageBatches";
import { MediaPage, type MediaInfo } from "./MediaPage";

const field = (name: string, type: string, label: string, extra: Record<string, unknown> = {}) =>
  ({ name, type, label, help: "", required: false, disabled: false, value: "", choices: null, maxLength: null, ...extra });
const IMAGES: MediaInfo = {
  kind: "images", title: "Imágenes", help: "Describe la imagen.", notice: "", job_type: "batch",
  batch: { endpoint: "/v1/images/generations", model: "image" },
  call: { path: "/v1/images/generations", model: "image", max: 4, wait: 20 },
  now: { unit_cost: 0.5, max: 1, refusal: "" }, waits: "", later: true, deferred_price: "la mitad de precio", remaining: 100,
  fields: [field("text", "textarea", "Instrucción") as never,
           field("quantity", "select", "Cantidad", { value: 1, choices: [["1", "1"], ["2", "2"]] }) as never,
           field("file", "file", "¿Muchas instrucciones? Un fichero con una por línea") as never],
};
const ESTIMATE = { type: "images", estimated_cost: "0.50", cost_text: "0,25", share: "", estimated_end: null, end: "esta noche", late: false, notice: "" };

/** Without the deferred jobs (FEATURE_JOBS): at once by the service. */
const AT_ONCE: MediaInfo = { ...IMAGES, call: null, batch: null, later: false, fields: IMAGES.fields.slice(0, 2) };
const PNG = btoa("\x89PNG fake");
const CALL = "/api/openai/v1/images/generations";

function context(more: Partial<QueveContext> = {}) {
  return { ...more, project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
           getToken: async () => "jwt-1", navigate: vi.fn() } as unknown as QueveContext;
}

beforeEach(() => {
  let made = 0;
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => `blob:${(made += 1)}`, revokeObjectURL: () => undefined }));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("a page of media", () => {
  it("one instruction: the call to the model that waits a little, and its images when there is room", async () => {
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json(IMAGES);
      if (r.url.startsWith("/api/queve/v1/jobs/estimate?type=call&quantity=2&model=image")) return json(ESTIMATE);
      if (r.url === CALL) {
        return new Response(JSON.stringify({ data: [{ b64_json: PNG }, { b64_json: PNG }] }),
                            { status: 200, headers: { "Preference-Applied": "wait=20", "Queve-Job": "job_1" } });
      }
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    expect(await screen.findByRole("heading", { name: "Imágenes" })).toBeVisible();
    await userEvent.type(screen.getByLabelText("Instrucción:"), "Un gato");
    await userEvent.selectOptions(screen.getByLabelText("Cantidad:"), "2");
    expect(await screen.findByText("~0,25 créditos", {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByText(/en unos segundos si hay sitio; si no,/)).toBeInTheDocument();
    // One button, not two.
    expect(screen.queryByRole("button", { name: /cuanto antes|cuando se pueda/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByRole("img", { name: "Imagen generada 2" })).toHaveAttribute("src", "blob:2");
    const saved = screen.getAllByRole("link", { name: "Descargar" })[0];
    expect(saved).toHaveAttribute("href", "blob:1");
    expect(saved).toHaveAttribute("download", "imagen-1.png");
    expect(screen.getByRole("link", { name: "«Trabajos»" })).toHaveAttribute("href", "/p/algoritmos/jobs/job_1");
    const made = sent.find((r) => r.url === CALL)!;
    expect(made.headers).toMatchObject({ Prefer: "respond-async, wait=20", Authorization: "Bearer jwt-1" });
    expect(made.body).toEqual({ model: "image", prompt: "Un gato", n: 2, response_format: "b64_json" });
    expect(sent.some((r) => r.url === "/api/queve/v1/media/images" && r.method === "POST")).toBe(false);
  });

  it("says how long it may take only of what goes in a batch", async () => {
    serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json({ ...IMAGES, waits: "Puede tardar horas." });
      return r.url.startsWith("/api/queve/v1/jobs/estimate") ? json(ESTIMATE) : json({ data: [] });
    });
    render(<MediaPage context={context()} kind="images" />);
    const text = await screen.findByLabelText("Instrucción:");
    await userEvent.type(text, "Un gato");
    expect(screen.queryByText("Puede tardar horas.")).toBeNull();
    await userEvent.type(text, "{Enter}Un perro");
    expect(await screen.findByText("Puede tardar horas.")).toBeVisible();
  });

  it("on a platform without prices nor notices, nothing is said of what it costs nor of who will tell them", async () => {
    const without = { ...AT_ONCE, call: IMAGES.call, batch: IMAGES.batch, later: true, now: { unit_cost: 0, max: 1, refusal: "" },
                      deferred_price: "", remaining: null, notice: "Lo que se genera aquí sale sin ninguna marca." };
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json(without);
      if (r.url === CALL) return json({ id: "job_1", url: "/p/algoritmos/jobs/job_1", status: "queued", priority: "normal" }, 202);
      if (r.url === "/api/queve/v1/jobs/job_1") return json({ status: "running", error: null });
      return undefined;
    });
    const { container } = render(<MediaPage context={context({ capabilities: ["jobs@1", "files@1", "pages@1"] })} kind="images" />);
    expect(await screen.findByRole("note")).toHaveTextContent("sin ninguna marca");
    await userEvent.type(screen.getByLabelText("Instrucción:"), "Un gato");
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByText(/si no, lo tendrás en «Trabajos»/)).toBeInTheDocument();
    expect(sent.some((r) => r.url.includes("estimate"))).toBe(false);
    expect(container.textContent).not.toMatch(/crédito|límite de 5 horas|avisa|avisamos/i);
  });

  it("without room, the job; and its images in the page when it ends", async () => {
    let asked = 0;
    serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json(IMAGES);
      if (r.url === CALL) return json({ id: "job_2", url: "/p/algoritmos/jobs/job_2", status: "queued", priority: "normal" }, 202);
      if (r.url === "/api/queve/v1/jobs/job_2") {
        asked += 1;
        return asked === 1 ? apiError("Ocupado.", 503) : json({ status: "completed", error: null });
      }
      if (r.url === "/api/queve/v1/jobs/job_2/response") return json({ data: [{ b64_json: PNG }] });
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    await userEvent.type(await screen.findByLabelText("Instrucción:"), "Un gato");
    vi.useFakeTimers({ shouldAdvanceTime: true, advanceTimeDelta: 200 });
    fireEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByRole("link", { name: "Ver el trabajo" })).toHaveAttribute("href", "/p/algoritmos/jobs/job_2");
    expect(screen.getByText(/ahora mismo no hay sitio/)).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Imagen generada 1" }, { timeout: 20000 })).toBeInTheDocument();
    expect(screen.queryByText(/ahora mismo no hay sitio/)).toBeNull();
    expect(asked).toBe(2);
  });

  it("a speech: a short text is a call, with its audio; a long one, a job of the service", async () => {
    const speech: MediaInfo = {
      ...IMAGES, kind: "speech", title: "Locución", job_type: "speech", batch: null,
      call: { path: "/v1/audio/speech", model: "tts", max: 10, wait: 20 }, now: { unit_cost: 0.001, max: 10, refusal: "" },
      fields: [field("text", "textarea", "Texto") as never,
               field("format", "select", "Formato", { value: "opus", choices: [["mp3", "MP3"], ["opus", "Opus"]] }) as never],
    };
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/speech" && r.method === "GET") return json(speech);
      if (r.url === "/api/queve/v1/media/speech") return json({ id: "job_3", url: "/p/algoritmos/jobs/job_3", message: "Encargado." }, 201);
      if (r.url === "/api/openai/v1/audio/speech") {
        return new Response("audio", { status: 200, headers: { "Content-Type": "audio/ogg", "Queve-Job": "job_1" } });
      }
      return undefined;
    });
    render(<MediaPage context={context()} kind="speech" />);
    await userEvent.type(await screen.findByLabelText("Texto:"), "Hola");
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByRole("link", { name: "Descargar OPUS" })).toHaveAttribute("download", "locucion.opus");
    expect(sent.find((r) => r.url === "/api/openai/v1/audio/speech")!.body)
      .toEqual({ model: "tts", input: "Hola", response_format: "opus" });
    await userEvent.type(screen.getByLabelText("Texto:"), " a todos los demás");
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByText("Encargado.")).toBeInTheDocument();
    const job = sent.find((r) => r.url === "/api/queve/v1/media/speech" && r.method === "POST")!;
    expect((job.body as FormData).get("mode")).toBe("later");
    expect((job.body as FormData).get("text")).toBe("Hola a todos los demás");
  });

  it("without the deferred jobs, at once by the service, with its price and its link to download it", async () => {
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/images" && r.method === "GET") return json(AT_ONCE);
      if (r.url === "/api/queve/v1/media/images") return json({ results: [{ kind: "image", url: "/api/queve/v1/media/result/t1?access=s" }], keep_minutes: 60 });
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    await userEvent.type(await screen.findByLabelText("Instrucción:"), "Un gato");
    expect(screen.getByText(/^~0,5 créditos/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByRole("img", { name: "Imagen generada 1" })).toHaveAttribute("src", "/api/queve/v1/media/result/t1?access=s");
    expect(screen.getByRole("link", { name: "Descargar" })).toHaveAttribute("href", "/api/queve/v1/media/result/t1?access=s&download=1");
    expect(screen.getByText(/No se guarda/)).toBeInTheDocument();
    const made = sent.find((r) => r.method === "POST")!;
    expect((made.body as FormData).get("mode")).toBe("now");
    expect(sent.some((r) => r.url.includes("/jobs"))).toBe(false);
    await userEvent.type(screen.getByLabelText("Instrucción:"), "{enter}Un perro");
    expect(screen.getByRole("button", { name: "Generar" })).toBeDisabled();
    expect(screen.getByText(/una sola instrucción/)).toBeVisible();
  });

  it("the images of one instruction that were ordered, in the list, to download them", async () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json(IMAGES);
      if (r.url.startsWith("/api/openai/v1/batches?")) return json({ data: [] });
      if (r.url === "/api/queve/v1/jobs?type=call&limit=50") {
        const job = { status: "completed", status_label: "Terminado", created_at: 1800000000 };
        return json({ data: [
          { ...job, id: "job_a", title: "Imagen", details: { call: { path: "/v1/images/generations", status: 200 } } },
          { ...job, id: "job_b", title: "Otra cosa", details: { call: { path: "/v1/chat/completions", status: 200 } } }] });
      }
      if (r.url === "/api/queve/v1/jobs/job_a/response") return json({ data: [{ b64_json: PNG }] });
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    expect(await screen.findByText(/Terminado · Imagen/)).toBeInTheDocument();
    expect(screen.queryByText(/Otra cosa/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Descargar" }));
    await waitFor(() => expect((click.mock.contexts[0] as HTMLAnchorElement)?.download).toBe("imagen-job_a.png"));
    click.mockRestore();
  });

  it("several instructions, a batch of the core with a line each; the notice with the link to it", async () => {
    let listed = 0;
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/images" && r.method === "GET") return json(IMAGES);
      if (r.url.startsWith("/api/queve/v1/jobs/estimate")) return json(ESTIMATE);
      if (r.url === "/api/openai/v1/batches" && r.method === "POST") return json({ id: "batch_1", status: "in_progress" });
      if (r.url.startsWith("/api/openai/v1/batches?")) {
        listed += 1;
        return json({ object: "list", data: listed === 1 ? [] : [{ id: "batch_1", endpoint: "/v1/images/generations",
          status: "completed", created_at: 1800000000, input_file_id: "file-in", output_file_id: "file-out",
          request_counts: { total: 2, completed: 2, failed: 0 } }] });
      }
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    await userEvent.type(await screen.findByLabelText("Instrucción:"), "Un gato{enter}Un perro");
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByRole("link", { name: "Ver el trabajo" })).toHaveAttribute("href", "/p/algoritmos/jobs/batch_1");
    expect(screen.getByText(/2 imágenes en un lote/)).toBeInTheDocument();
    // What it would cost is asked with its images: the instructions by the copies.
    await waitFor(() => expect(sent.map((r) => r.url)).toContain("/api/queve/v1/jobs/estimate?type=batch&quantity=2&model=image&amount=2"));
    const batch = sent.find((r) => r.url === "/api/openai/v1/batches" && r.method === "POST")!;
    expect(batch.body).toEqual({ endpoint: "/v1/images/generations", completion_window: "24h", metadata: { from: "media" },
      requests: ["Un gato", "Un perro"].map((prompt, i) => ({ custom_id: `00${i + 1}`, method: "POST",
        url: "/v1/images/generations", body: { model: "image", prompt, n: 1, response_format: "b64_json" } })) });
    // Not a job of media: nothing to its route.
    expect(sent.some((r) => r.url === "/api/queve/v1/media/images" && r.method === "POST")).toBe(false);
    expect(await screen.findByRole("button", { name: "Descargar ZIP" })).toBeVisible();
  });

  it("the visible label goes in the request only if it is asked, also in each line of a batch", async () => {
    const info = { ...IMAGES, fields: [...IMAGES.fields, field("visible_label", "checkbox", "Poner «IA»", { value: false }) as never] };
    const sent = serve((r) => {
      if (r.url === "/api/queve/v1/media/images") return json(info);
      if (r.url === CALL) return json({ data: [{ b64_json: PNG }] });
      if (r.url === "/api/openai/v1/batches" && r.method === "POST") return json({ id: "batch_1" });
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    const text = await screen.findByLabelText("Instrucción:");
    await userEvent.type(text, "Un gato");
    const send = async () => userEvent.click(screen.getByRole("button", { name: "Generar" }));
    await send();
    await screen.findByRole("img", { name: "Imagen generada 1" });
    await userEvent.click(screen.getByRole("checkbox", { name: /Poner «IA»/ }));
    await send();
    await vi.waitFor(() => expect(sent.filter((r) => r.url === CALL)).toHaveLength(2));
    const [first, second] = sent.filter((r) => r.url === CALL).map((r) => r.body as Record<string, unknown>);
    expect(first).not.toHaveProperty("visible_label");
    expect(second).toEqual({ ...first, visible_label: true });
    await userEvent.type(text, "{enter}Un perro");
    await send();
    await vi.waitFor(() => expect(sent.some((r) => r.url === "/api/openai/v1/batches" && r.method === "POST")).toBe(true));
    const batch = sent.find((r) => r.url === "/api/openai/v1/batches" && r.method === "POST")!.body as
      { requests: { body: Record<string, unknown> }[] };
    expect(batch.requests.map((l) => l.body.visible_label)).toEqual([true, true]);
  });

  it("the ZIP of a batch of images: its PNGs and the index with the instruction of each one", () => {
    const png = btoa("\x89PNG fake");
    const output = [{ custom_id: "001", response: { status_code: 200, body: { data: [{ b64_json: png }, { b64_json: png }] } } },
                    { custom_id: "002", response: { status_code: 200, body: { data: [{ b64_json: png }] } } }]
      .map((l) => JSON.stringify(l)).join("\n");
    const input = [{ custom_id: "001", body: { prompt: "Un gato" } }, { custom_id: "002", body: { prompt: "Un perro" } }]
      .map((l) => JSON.stringify(l)).join("\n");
    const made = imagesZip(output, input);
    const text = new TextDecoder("latin1").decode(made);
    expect(Array.from(made.slice(0, 4))).toEqual([0x50, 0x4b, 0x03, 0x04]);
    for (const name of ["001-1.png", "001-2.png", "002-1.png", "index.json"]) expect(text).toContain(name);
    expect(text).toContain('"prompt": "Un perro"');
    expect(Array.from(made.slice(-22, -18))).toEqual([0x50, 0x4b, 0x05, 0x06]);
  });

  it("the errors of each field, and a busy service says so, keeping the text", async () => {
    let tries = 0;
    serve((r) => {
      if (r.url === "/api/queve/v1/media/images" && r.method === "GET") return json(AT_ONCE);
      if (r.url.startsWith("/api/queve/v1/jobs/estimate")) return json(ESTIMATE);
      if (r.url === "/api/queve/v1/media/images") {
        tries += 1;
        return tries === 1 ? apiError("Revisa el formulario.", 400, "invalid_fields", { form: { text: ["Escribe una instrucción."] } })
          : apiError("Ocupado.", 503, "service_busy");
      }
      return undefined;
    });
    render(<MediaPage context={context()} kind="images" />);
    await userEvent.type(await screen.findByLabelText("Instrucción:"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByText("Escribe una instrucción.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Generar" }));
    expect(await screen.findByText(/El servicio está muy ocupado ahora/)).toHaveTextContent("tu texto sigue en el formulario");
    expect(screen.getByLabelText("Instrucción:")).toHaveValue("x");
  });

  it("a service that the project does not offer: the error of the API", async () => {
    serve(() => apiError("Tu proyecto no ofrece este servicio.", 404, "not_found"));
    render(<MediaPage context={context()} kind="video" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Tu proyecto no ofrece este servicio.");
  });
});
