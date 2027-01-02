// Adds to the compiled Spanish translation of LibreChat the texts of translations-es.json
// (Dockerfile). The chat loads the translations from the plain object of the module
// (key:`value`), so the new entries go right after an anchor entry of that object. It fails if a
// key is already translated (drop it from the file) or the anchor is not there.
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";

const dir = "/app/client/dist/assets";
const file = `${dir}/${readdirSync(dir).find((f) => /^locale-es\..*\.js$/.test(f))}`;
const texts = Object.entries(JSON.parse(readFileSync(new URL("./translations-es.json", import.meta.url))))
  .filter(([key]) => key !== "_");
let source = readFileSync(file, "utf8");
for (const [key] of texts) {
  if (new RegExp(`[,{]${key}:`).test(source)) throw new Error(`Spanish text of ${key} already present: remove it`);
}
const anchor = /com_ui_upload_image_input:[A-Za-z0-9_$]+/;
if ((source.match(new RegExp(anchor.source, "g")) || []).length !== 1) throw new Error("anchor not found once");
const literal = (text) => "`" + text.replace(/[`\\]/g, "\\$&").replace(/\$\{/g, "\\${") + "`";
source = source.replace(anchor, (found) => found + texts.map(([key, text]) => `,${key}:${literal(text)}`).join(""));
for (const [key] of texts) {
  if ((source.match(new RegExp(`[,{]${key}:`, "g")) || []).length !== 1) throw new Error(`${key} not added`);
}
writeFileSync(file, source);
rmSync(`${file}.br`, { force: true });
writeFileSync(`${file}.gz`, gzipSync(source, { level: 9 }));
console.log(`${texts.length} Spanish texts added to ${file}`);
