# Official LibreChat image with small patches (each one explained where it is applied): the speech
# engine by default, the target of the links of the footer, the address of each project, the script of the window
# of the chat, the pages of the keys of the agents API hidden, and fixes to the Spanish translation:
#   - com_ui_upload_provider: the upload option that sends a file straight to the model, which
#     LibreChat v0.8.9 calls «Subir al Proveedor». Our models only take images that way: it
#     reuses «Subir imagen» (com_ui_upload_image_input);
#   - those of translations-es.json (translate.mjs): strings that LibreChat lacks in Spanish (they
#     show in English), or whose words we change: the web search, «MCP Servers» and the
#     «Projects» of LibreChat, which are «carpetas» so that they are not taken for those of queve;
# and the options to attach a file (attach-menu.mjs): «Documento corto», «Documento largo» and «Imagen», of the same
# rank, instead of «From Local Computer» and the file search hidden behind «More ways to upload»; and the
# citations of the file search (citations.mjs), which keep their fragment and let the script of the portal open its
# viewer at the cited passage; and the thumbnails of the attached images, with the address of the project (images.mjs); and what the
# platform refuses, in its own words (errors.mjs).
# The build fails if the file has changed shape (and translate.mjs, if a string it adds is
# already translated: drop it from the list).
FROM ghcr.io/librechat-ai/librechat:v0.8.9@sha256:4a3967a47031c1fdba8302a6a341be7671101e40b617f7934ba25aac69fcea2b
USER root
# The chat loads the translations from the plain object of the module (key:value), not from the
# getters (key:()=>variable). New entries go right after an anchor entry of that object.
RUN set -eu; cd /app/client/dist/assets; \
    f=$(ls locale-es.*.js | grep -E '\.js$'); \
    image=$(grep -oE '[,{]com_ui_upload_image_input:[A-Za-z0-9_$]+' "$f" | sed 's/.*://'); \
    test "$(printf '%s\n' "$image" | wc -l)" = 1 && test -n "$image"; \
    test "$(grep -oE '[,{]com_ui_upload_provider:[A-Za-z0-9_$]+[,}]' "$f" | wc -l)" = 1; \
    sed -i -E "s/([,{]com_ui_upload_provider:)[A-Za-z0-9_\$]+([,}])/\1${image}\2/" "$f"; \
    test "$(grep -oE '[,{]com_ui_upload_provider:[A-Za-z0-9_$]+' "$f" | sed 's/.*://')" = "$image"; \
    rm -f "$f.br"; gzip -9kf "$f"; chown node:node "$f" "$f.gz"
COPY translate.mjs translations-es.json attach-menu.mjs citations.mjs images.mjs errors.mjs /tmp/translate/
RUN set -eu; node /tmp/translate/translate.mjs; menu=$(node /tmp/translate/attach-menu.mjs); \
    cited=$(node /tmp/translate/citations.mjs); images=$(node /tmp/translate/images.mjs); errors=$(node /tmp/translate/errors.mjs); rm -rf /tmp/translate; \
    cd /app/client/dist/assets; f=$(ls locale-es.*.js | grep -E '\.js$'); chown node:node "$f" "$f.gz" "$menu" "$menu.gz"; \
    for c in $cited $images $errors; do chown node:node "$c" "$c.gz"; done
# The microphone and the speaker use the models of the service by default, not those of the
# browser: the speech recognition of Chrome sends the audio to Google's servers. The engine the
# client takes is "external" or "browser", but librechat.yaml (speechTab) only accepts "openai"
# or "azureOpenAI", which the client then resets to "browser": the default of the client is
# changed instead. People can still choose the browser in Settings > Speech.
RUN set -eu; cd /app/client/dist/assets; \
    f=$(grep -l 'engineSTT:[A-Za-z0-9_$]*(`engineSTT`,`browser`' *.js); \
    test "$(printf '%s\n' "$f" | wc -l)" = 1; \
    for key in engineSTT engineTTS; do \
      test "$(grep -o "$key:[A-Za-z0-9_\$]*(\`$key\`,\`browser\`[,)]" "$f" | wc -l)" = 1; \
      sed -i -E "s/($key:[A-Za-z0-9_\$]+\(\`$key\`,)\`browser\`([,)])/\1\`external\`\2/" "$f"; \
      test "$(grep -o "$key:[A-Za-z0-9_\$]*(\`$key\`,\`external\`[,)]" "$f" | wc -l)" = 1; \
    done; \
    rm -f "$f.br"; gzip -9kf "$f"; chown node:node "$f" "$f.gz"
# The links of the footer (CUSTOM_FOOTER in compose.yaml) go back to the project and to the jobs:
# since v0.8.8 LibreChat opens every link of the footer in a new tab. Those of the service itself
# (relative addresses, starting with . or /) open in the same tab again; the others, in a new one.
RUN set -eu; cd /app/client/dist/assets; \
    old='className:`text-text-muted underline`,href:\([A-Za-z_$]*\),target:`_blank`'; \
    f=$(grep -l "$old" *.js); \
    test "$(printf '%s\n' "$f" | wc -l)" = 1; \
    test "$(grep -o "$old" "$f" | wc -l)" = 1; \
    sed -i "s#$old#className:\`text-text-muted underline\`,href:\1,target:/^[./]/.test(\1)?\`_self\`:\`_blank\`#" "$f"; \
    test "$(grep -o 'target:/^\[./\]/.test(' "$f" | wc -l)" = 1; \
    rm -f "$f.br"; gzip -9kf "$f"; chown node:node "$f" "$f.gz"
# The chat of each project under its own address, /p/<id>/chat/app/ (docs/design/addresses.md and
# docs/design/custom-services.md, 4.5): the proxy gives each project its cookies, and the client
# takes the address of its API and the base of its routes from <base>, which this script sets to
# the prefix of the page before anything else is loaded. LibreChat itself does not change. The
# build fails if <base> is not where it is expected.
RUN set -eu; f=/app/client/dist/index.html; \
    test "$(grep -c '<base href="/" />' "$f")" = 1; \
    sed -i 's#<base href="/" />#&<script>(function(){var m=location.pathname.match(/^\\/p\\/[0-9][0-9a-hjkmnp-tv-z]{9}\\/chat\\/app\\//);if(m)document.querySelector("base").setAttribute("href",m[0]);})();</script>#' "$f"; \
    test "$(grep -c 'chat\\/app\\/' "$f")" = 1; \
    rm -f "$f.gz" "$f.br"; chown node:node "$f"
# The window of the chat (docs/design/chat-processor.md): the script of the chat that asks how to read an attached
# PDF (services/chat/frontend/src/chat_attach/, a module of its build with a name without a hash, which the portal
# serves), loaded before the code of LibreChat (a module before its module runs before it), so that its listeners
# hold the PDF before those of LibreChat. It does nothing if the project does not offer it, and if the portal does not
# answer, the PDF goes on as always. The build fails if the entry of LibreChat is not where expected.
RUN set -eu; f=/app/client/dist/index.html; \
    test "$(grep -c '<script type="module" crossorigin src="./assets/index\.' "$f")" = 1; \
    sed -i 's#<script type="module" crossorigin src="./assets/index\.#<script type="module" src="/static/chat/chat-attach.js"></script>&#' "$f"; \
    test "$(grep -c 'chat-attach.js' "$f")" = 1; \
    rm -f "$f.gz" "$f.br"; chown node:node "$f"
# The role USER uses the agents remotely (interface.remoteAgents in config/chat/librechat.yaml), because the
# portal calls the agents API with a key of each identity (docs/backlog/public-api.md, 6). Those keys are
# made only by the portal, so the pages of the client that create them (the «Agent API Keys» of the
# settings, and those of the panel of agents) are hidden: the client takes that the role cannot. The proxy
# does not publish that API either. The build fails unless there are exactly the two checks of v0.8.9.
RUN set -eu; cd /app/client/dist/assets; \
    re='[A-Za-z_$][A-Za-z0-9_$]*\(\{permissionType:[A-Za-z_$][A-Za-z0-9_$]*\.REMOTE_AGENTS,permission:[A-Za-z_$][A-Za-z0-9_$]*\.USE\}\)'; \
    files=$(grep -lE "$re" *.js); \
    test "$(printf '%s\n' "$files" | wc -l)" = 2; \
    for f in $files; do \
      test "$(grep -oE "$re" "$f" | wc -l)" = 1; \
      sed -i -E "s/$re/!1/" "$f"; \
      test "$(grep -cE "$re" "$f" || true)" = 0; \
      rm -f "$f.br"; gzip -9kf "$f"; chown node:node "$f" "$f.gz"; \
    done
USER node
