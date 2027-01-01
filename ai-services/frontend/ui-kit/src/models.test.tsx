import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { about, ModelChooser, type ModelOption } from "./models";

const bare: ModelOption = { name: "bare", type: null, description: "", exact: null, context: null, vision: null, reasoning: null, tools: null,
                            prices: null };
const chat: ModelOption = { name: "llm-chat", type: "chat", description: "Uso general", exact: "qwen3.6-35b-a3b", context: 32768, vision: true,
                            reasoning: false, tools: true, prices: [{ of: "input", credits: 0.0025, per: 1000, unit: "token" },
                                                                    { of: "output", credits: 1, per: 1000, unit: "token" }] };

describe("the chooser of the model", () => {
  it("says what a model is and what it costs", () => {
    expect(about(chat)).toEqual(["Uso general.", "32.768 tokens de contexto, ve imágenes, usa herramientas.",
                                 "0,0025 créditos por 1.000 tokens de entrada y 1 crédito por 1.000 tokens de salida."]);
    expect(about({ ...chat, prices: [{ of: "output", credits: 0, per: 1, unit: "image" }] }).at(-1)).toBe("Gratis.");
  });

  it("says what is not known, and does not take it for a no", () => {
    expect(about(bare)).toEqual(["No se sabe de qué tipo es, su contexto, si ve imágenes, si razona, si usa herramientas, su precio."]);
  });

  it("gives the one that the person chooses, with what it is", async () => {
    const choose = vi.fn();
    render(<ModelChooser id="m" models={[chat, bare]} value="" onChange={choose} />);
    expect(screen.getByLabelText("Modelo")).toHaveValue("llm-chat");
    expect(screen.getByLabelText("Modelo")).toHaveAccessibleDescription(/ve imágenes.*0,0025 créditos/);
    await userEvent.selectOptions(screen.getByLabelText("Modelo"), "bare (no se sabe de qué tipo es)");
    expect(choose).toHaveBeenCalledWith("bare");
  });

  it("asks nothing with only one", () => {
    const { container } = render(<ModelChooser id="m" models={[chat]} value="" onChange={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
