// The citations of the file search, to the point of the document (Dockerfile; docs/design/chat-processor.md, 6.2).
// In LibreChat v0.8.9 a citation of a file (turn0file0 in the answer) only keeps the file, its pages and its
// relevance, and pressing it opens a window with its details and «Descargar». Two changes, so that the script of the
// portal (services/chat/frontend/src/chat_attach/main.ts) can open its viewer at the cited passage when the file is a text that queve
// read:
//   - the citation keeps the text of its fragment (`content`, which the file search gives and LibreChat leaves out);
//   - before opening its window, LibreChat asks window.queveCite(source): if it answers true, the script has taken
//     the citation; if not (or without the script), LibreChat does as always.
// The build fails if the code of LibreChat has changed shape.
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";

const dir = "/app/client/dist/assets";
const name = "[A-Za-z_$][A-Za-z0-9_$]*";
const ask = (source) => `!(window.queveCite&&window.queveCite(${source}))`;
const patches = [
  {
    what: "the text of the fragment in the citations of files",
    pattern: new RegExp(`references:(${name})\\.map\\((${name})=>\\(\\{title:\\2\\.fileName`),
    change: (m) => `references:${m[1]}.map(${m[2]}=>({content:${m[2]}.content||\`\`,title:${m[2]}.fileName`,
  },
  {
    what: "a citation of one file",
    pattern: new RegExp(`\\{isFileType:(${name}),fileId:(${name}),fileMeta:${name},fileName:${name},filePages:${name},`
      + `fileRelevance:${name},filePageRelevance:${name}\\}=(${name})\\((${name})\\),\\[(${name}),(${name})\\]=`
      + `\\(0,(${name})\\.useState\\)\\(!1\\),(${name})=\\(0,\\7\\.useCallback\\)\\((${name})=>\\{\\9\\.preventDefault\\(\\),`
      + `\\9\\.stopPropagation\\(\\),\\1&&\\2&&\\6\\(!0\\)\\},\\[\\1,\\2\\]\\)`),
    change: (m) => m[0].replace(`${m[1]}&&${m[2]}&&${m[6]}(!0)},[${m[1]},${m[2]}])`,
      `${m[1]}&&${m[2]}&&${ask(m[4])}&&${m[6]}(!0)},[${m[1]},${m[2]},${m[4]}])`),
  },
  {
    what: "a citation of several sources",
    pattern: new RegExp(`\\{isFileType:(${name}),fileId:(${name}),fileMeta:${name},fileName:${name},filePages:${name},`
      + `fileRelevance:${name},filePageRelevance:${name}\\}=(${name})\\((${name})\\),(${name})=(${name})=>\\{`
      + `\\6\\.preventDefault\\(\\),\\6\\.stopPropagation\\(\\),\\1&&\\2&&(${name})\\(!0\\)\\}`),
    change: (m) => m[0].replace(`${m[1]}&&${m[2]}&&${m[7]}(!0)}`, `${m[1]}&&${m[2]}&&${ask(m[4])}&&${m[7]}(!0)}`),
  },
];

const changed = new Set();
for (const patch of patches) {
  const files = readdirSync(dir).filter((f) => f.endsWith(".js") && patch.pattern.test(readFileSync(`${dir}/${f}`, "utf8")));
  if (files.length !== 1) throw new Error(`${patch.what}: in ${files.length} files`);
  const file = `${dir}/${files[0]}`;
  const source = readFileSync(file, "utf8");
  const found = [...source.matchAll(new RegExp(patch.pattern.source, "g"))];
  if (found.length !== 1) throw new Error(`${patch.what}: found ${found.length} times`);
  const next = source.replace(found[0][0], patch.change(found[0]));
  if (next === source) throw new Error(`${patch.what}: not changed`);
  writeFileSync(file, next);
  changed.add(file);
}
for (const file of changed) {
  rmSync(`${file}.br`, { force: true });
  writeFileSync(`${file}.gz`, gzipSync(readFileSync(file), { level: 9 }));
  console.log(file);        // the Dockerfile gives them to the user of the chat
}
