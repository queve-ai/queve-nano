// The texts of the lists, which are a module of their own (page.js): in English in the code, and in the catalogue of
// each other language.
import { addTexts } from "@queve/ui-kit/texts";
import es from "./locale/es.json";

addTexts("es", es);

export { language, t } from "@queve/ui-kit/texts";
