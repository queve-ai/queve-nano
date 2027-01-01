// The options to attach a file in the chat (Dockerfile; docs/design/chat-processor.md, 7). LibreChat v0.8.9 offers
// «Desde Computadora Local» (the file goes to the model as it is: images to the model, the text of the documents
// pasted in the conversation) and, behind «More ways to upload», «Upload for file search». They become three
// options of the same rank, named after what they are for:
//   - «Documento corto» (the option «Desde Computadora Local»): the whole text goes in the conversation;
//   - «Long document» (the option of the file search, out of «More ways to upload»): the model searches it for the
//     passages it needs;
//   - «Imagen», which LibreChat shows only without its unified upload: the file chooser only offers images (the
//     script of the window of the chat warns when the model of the conversation does not see them).
// The texts in Spanish come from translations-es.json; those in English are added here, next to those of LibreChat.
// The other places that use the old texts (the panel of the agents, the window of a dropped file) do not change. The
// build fails if the code of LibreChat has changed shape.
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";

const dir = "/app/client/dist/assets";
const english = {
  com_ui_queve_attach_short: "Short document (read whole)",
  com_ui_queve_attach_long: "Long document (searched)",
  com_ui_queve_attach_image: "Image",
};
const name = "[A-Za-z_$][A-Za-z0-9_$]*";
const files = readdirSync(dir).filter((f) => /^index\..*\.js$/.test(f)
  && readFileSync(`${dir}/${f}`, "utf8").includes("`com_ui_upload_file_search`"));
if (files.length !== 1) throw new Error(`the code of the options to attach is not in one file: ${files}`);
const file = `${dir}/${files[0]}`;
let source = readFileSync(file, "utf8");

function once(pattern, what) {
  const found = [...source.matchAll(new RegExp(pattern, "g"))];
  if (found.length !== 1) throw new Error(`${what}: found ${found.length} times`);
  return found[0];
}

// The unified upload of LibreChat, and the hook that makes its options.
const unified = once(`isUnifiedMode:(${name})=!1`, "the unified upload")[1];
const local = once(`label:(${name})\\((${name})===\`local\`\\?\`com_files_upload_local_machine\`:`, "«Desde Computadora Local»");
source = source.replace(local[0], `label:${local[1]}(${local[2]}===\`local\`?\`com_ui_queve_attach_short\`:`);

// The image option of the upload that is not unified, copied after that of the file search for the unified one.
const image = once(`(${name})\\.push\\(\\{id:\`\\$\\{(${name})\\}:image\`,label:${name}\\(\`com_ui_upload_image_input\`\\),`
  + `primary:!0,[^]*?\`image\`\\)\\}\\}\\)`, "the option «Subir imagen»");
const search = once(`\\.push\\(\\{id:\`\\$\\{${name}\\}:file_search\`,label:(${name})\\(\`com_ui_upload_file_search\`\\),`
  + `[^]*?\\}\\}\\)`, "the option of the file search");
const copy = image[0].replace("`com_ui_upload_image_input`", "`com_ui_queve_attach_image`");
source = source.replace(search[0], search[0]
  .replace(`label:${search[1]}(\`com_ui_upload_file_search\`),`, `primary:!0,label:${search[1]}(\`com_ui_queve_attach_long\`),`)
  + `,${unified}&&${image[2]}===\`local\`&&${copy}`);

// The texts in English, after one of LibreChat.
const anchor = once("com_ui_upload_file_search:`Upload for File Search`", "the English texts");
source = source.replace(anchor[0], anchor[0] + Object.entries(english).map(([k, v]) => `,${k}:\`${v}\``).join(""));

for (const key of Object.keys(english)) once(`\`${key}\``, `the option ${key}`);
writeFileSync(file, source);
rmSync(`${file}.br`, { force: true });
writeFileSync(`${file}.gz`, gzipSync(source, { level: 9 }));
console.log(file);              // the Dockerfile gives it to the user of the chat
