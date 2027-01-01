// The language of the frame and of the services, in the header: the cookie that the server reads (queve_service/languages.py). The page is
// loaded again, because most of its texts come from the server or are already shown.
import { language } from "@queve/ui-kit/texts";
import { texts } from "./texts";

const COOKIE = "queve_language";
const YEAR = 365 * 24 * 3600;
/** Each one with its own name, for who does not read the other. */
const LANGUAGES = { en: "English", es: "Español" };

function choose(name: string): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${COOKIE}=${name}; Path=/; Max-Age=${YEAR}; SameSite=Lax${secure}`;
  // ?lang= of the address would win over the cookie.
  const url = new URL(window.location.href);
  if (!url.searchParams.has("lang")) return window.location.reload();
  url.searchParams.delete("lang");
  window.location.replace(url.href);
}

export function LanguageSelect() {
  return (
    <select style={{ width: "auto", padding: "6px 8px" }} aria-label={texts.language} value={language()} onChange={(event) => choose(event.target.value)}>
      {Object.entries(LANGUAGES).map(([name, label]) => <option key={name} value={name} lang={name}>{label}</option>)}
    </select>
  );
}
