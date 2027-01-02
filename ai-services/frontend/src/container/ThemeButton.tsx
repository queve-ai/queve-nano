// The button of the theme, in the header.
import { useEffect, useState } from "react";
import { Icon } from "@queve/ui-kit/icons";
import { texts } from "./texts";
import { apply, remember, resolve, type Theme } from "@queve/ui-kit/theme";

function systemTheme(): Theme {
  return resolve("system");
}

function currentTheme(): Theme {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

/** The button of the theme, as /site/theme.js does it in the pages of Django: each press goes to the other theme; if it is
 * the one of the system, the choice is forgotten. Without data-theme-toggle: theme.js would bind it too, and two presses
 * would cancel each other. */
export function ThemeButton() {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  useEffect(() => {
    // Another tab, or the system, changed it (theme.js keeps <html> in step).
    const again = () => setTheme(currentTheme());
    const observer = new MutationObserver(again);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  const dark = theme === "dark";
  const label = dark ? texts.lightTheme : texts.darkTheme;
  function toggle() {
    const next: Theme = dark ? "light" : "dark";
    remember(next === systemTheme() ? "system" : next);
    setTheme(apply(next));
  }
  return (
    <button type="button" className="icon-btn" aria-label={label} title={label} onClick={toggle}>
      <Icon name={dark ? "tema-claro" : "tema-oscuro"} />
    </button>
  );
}
