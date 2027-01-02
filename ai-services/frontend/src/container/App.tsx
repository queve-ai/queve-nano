// The frame of the pages of the AI services on another platform than queve (docs/design/platform-adapter.md, 6): who has signed in,
// the project that pays, the services and the page of each one. With the style and some pieces of the shell of queve, and nothing
// of its management. What it asks: platform-adapter/container/services_container/views.py.
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { getJSON, postJSON } from "@queve/ui-kit/api";
import { sessionTokens, TokenError } from "@queve/ui-kit/context-token";
import { Icon } from "@queve/ui-kit/icons";
import { useLoad } from "@queve/ui-kit/load";
import { errorText, Field, Messages, type Message } from "@queve/ui-kit/portal";
import { forget } from "@queve/ui-kit/private-storage";
import type { ServicePage } from "./page";
import { go, match, ownLink, useLocation } from "./router";
import { ServiceComponent } from "./ServiceComponent";
import { ThemeButton } from "./ThemeButton";
import { JobPage, JobsPage } from "./Jobs";
import { LanguageSelect } from "./LanguageSelect";
import { texts } from "./texts";

interface Credit { limit: number; limit_remaining: number | null; limit_reset: string | null }
/** What ends first. `of`: whose it is, if the platform says it; `own`: that of the person in the project, though the other one ends before. */
interface Limit extends Credit { of?: "person" | "project" | "key"; own?: Credit }
/** `refusal`: why it cannot be used here; `lacking`, why some of the services cannot be used in it, by their `id`. */
interface Project {
  id: string; uid: string; address: string | null; name: string; personal: boolean; limit: Limit | null; refusal: string; lacking: Record<string, string>;
  /** Of those in `lacking`, the ones that its owners do not let its consumers use: they are not shown. */
  withheld?: string[];
  /** Whether the person is one of the owners or the editors of a shared project. */
  manages?: boolean;
}
/** `service`, the one that its token is for; `offered`, which of those that it offers. */
type Page = ServicePage & { offered: string };
/** `waits`: what is said above its pages of how long it may take, if the platform makes it when it has room. `own`: the page that it
    serves itself (own-pages@1), where it has none of the frame. */
/** `state`: whether some machine has its models (`stopped`: none now; `missing`: they are not installed), and `notice` says it. `worse`: what
 * it does worse without others, for who manages the project. */
interface Service {
  id: string; name: string; note: string; waits?: string; pages: Page[]; own?: string;
  state?: "here" | "stopped" | "missing"; notice?: string; worse?: string[];
}
interface SignedOut { sign_in: "keycloak" | "password"; person: null }
interface SignedIn {
  sign_in: "keycloak" | "password"; person: { name: string }; projects: Project[]; gone: string[]; gives_keys: boolean;
  keys_url: string; services: Service[]; capabilities: string[];
  /** Where the services are part of a platform: its projects, and the page of one ({project}). */
  platform?: { projects: string; project: string };
}

const UNDER = { display: "block", marginTop: 8 } as const;
const PROJECT = "/p/:project/";
const JOBS = "/p/:project/jobs/";
const JOB = "/p/:project/jobs/:job";
const segment = (pathname: string) => match(PROJECT, `/p/${pathname.split("/")[2] ?? ""}/`)?.project ?? "";

/** Whoever embeds a page, or links to it, may fix the project that pays: /p/<uid>/…?fixed. Nobody chooses another one, and all the
 * addresses keep it. It is only of these pages: the server checks each time that the person may pay with it. */
const isFixed = (search: string) => new URLSearchParams(search).has("fixed");
const FIXED = "?fixed=";

/** Goes to an address of the frame; with the project fixed, always in it. */
const move = (url: string) => {
  const target = new URL(url, window.location.href);
  if (isFixed(window.location.search)) {
    const [, , , ...rest] = target.pathname.split("/");
    target.pathname = `/p/${window.location.pathname.split("/")[2] ?? ""}/${rest.join("/")}`;
    target.searchParams.set("fixed", "");
  }
  go(target.pathname + target.search + target.hash);
};

/** The address of the page of a service in a project. A page with more parameters is only opened from another one. */
const addressOf = (page: ServicePage, project: string) => page.path.replace(":project", project);

export function App({ csrf, title }: { csrf: string; title: string }) {
  const { pathname, search } = useLocation();
  const { data: state, failed, reload, refresh, setData } = useLoad(() => getJSON<SignedIn | SignedOut>("/frame/state"));
  const [ended, setEnded] = useState(false);
  // What has changed, without taking the page away from whoever is writing in it: the services stay as they came.
  const check = useCallback(async () => {
    try {
      const now = await getJSON<SignedIn | SignedOut>("/frame/state");
      if (now.person) setData((before) => (before?.person ? { ...now, services: before.services } : now));
      else setEnded(true);
    } catch {
      // It is not known now: the next time.
    }
  }, [setData]);
  // The pages of the frame. The others of a project, a service serves them (its own pages): the browser opens them.
  // `check` keeps the services, and so these: with others, the page where somebody writes would start again.
  const services = state?.person ? state.services : undefined;
  const paths = useMemo(() => (services ?? []).flatMap((s) => s.pages).map((page) => page.path), [services]);
  const own = useCallback((path: string) => path === "/" || [PROJECT, JOBS, JOB, ...paths].some((known) => match(known, path)), [paths]);
  const navigate = useCallback((url: string) => {
    const target = new URL(url, window.location.href);
    if (target.origin === window.location.origin && own(target.pathname)) move(url);
    else window.location.assign(url);
  }, [own]);
  const last = useRef(pathname);
  useEffect(() => {
    if (last.current !== pathname) void check();        // what is left of the limit, after using a service
    last.current = pathname;
  }, [pathname, check]);
  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const url = ownLink(event, own);
      if (!url) return;
      event.preventDefault();
      move(url);
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, [own]);

  const fixed = isFixed(search);
  // The only project that may pay needs nobody to choose it; whoever gives their keys may add another one.
  const only = state?.person && !state.gives_keys && state.projects.length === 1 ? state.projects[0] : undefined;
  const at = pathname === "/" && only && !fixed ? `/p/${only.id}/` : pathname;
  const id = segment(at);
  const project = state?.person ? state.projects.find((p) => [p.id, p.uid, p.address].includes(id)) : undefined;
  const found = project && state?.person
    ? state.services.flatMap((s) => s.pages.map((page) => ({ page, waits: s.waits, params: match(page.path, at) }))).find((f) => f.params) : undefined;
  const [payer, service] = [project?.id ?? "", found?.page.service ?? ""];
  const tokens = useMemo(() => {
    const ask = sessionTokens(payer, csrf, service);
    return async () => {
      try {
        return await ask();
      } catch (cause) {
        if (cause instanceof TokenError) void check();
        throw cause;
      }
    };
  }, [payer, service, csrf, check]);

  const job = match(JOB, at)?.job;
  const [jobTitle, setJobTitle] = useState("");
  let content: ReactNode;
  let name = "";
  if (!state) {
    content = failed ? <><p className="error" role="alert">{failed}</p><button type="button" onClick={reload}>{texts.retry}</button></>
      : <p className="muted">{texts.loading}</p>;
  } else if (!state.person) {
    name = texts.signIn.title;
    content = <SignIn how={state.sign_in} back={pathname + search} />;
  } else {
    const service = state.services.find((one) => one.id === found?.page.offered);
    const refusal = project && (project.refusal || project.lacking[found?.page.offered ?? ""] || (service?.state === "missing" && service.notice));
    if (at === "/" && !fixed) {
      name = texts.projects.title;
      content = <Projects state={state} refresh={refresh} />;
    } else if (!project) {
      // Never another one instead: somebody else would pay.
      name = texts.noProject.title;
      content = <><h1>{name}</h1><p role="alert">{fixed ? texts.noProject.fixed : texts.noProject.text}</p></>;
    } else if (match(JOBS, at)) {
      // Those already ordered are seen though the project cannot pay any more.
      name = texts.jobs.title;
      content = <JobsPage key={project.id} project={project.id} manages={project.manages} />;
    } else if (job) {
      name = jobTitle || texts.jobs.one;
      content = <JobPage key={job} id={job} project={project.id} named={setJobTitle} leave={move} />;
    } else if (refusal) {
      name = found?.page.title ?? texts.services.title;
      content = <><h1>{name}</h1><p className="error" role="alert">{refusal}</p></>;
    } else if (match(PROJECT, at)) {
      name = texts.services.title;
      content = <Services services={state.services} project={project} />;
    } else if (found) {
      name = found.page.title;
      content = <>
        {project.manages && found.page.service === "media" && <p className="muted">{texts.jobs.teamSees}</p>}
        <Availability service={service} manages={!!project.manages} />
        {found.waits && !service?.notice && <p className="note" role="note"><Icon name="info" /><span>{found.waits}</span></p>}
        <ServiceComponent key={at} page={found.page} params={found.params!} navigate={navigate} csrf={csrf}
          head={{ project: { id: project.id, address: null, name: project.name } }} tokens={tokens} capabilities={state.capabilities} />
      </>;
    } else {
      name = texts.notFound;
      content = <><h1>{texts.notFound}</h1><p>{texts.notFoundText}</p></>;
    }
  }
  useEffect(() => {
    document.title = [name, project?.name, title].filter(Boolean).join(" · ");
  }, [name, project?.name, title]);

  // A page that takes the whole window (frame = "bar" in its [[page]]: the chat), as in the shell of queve (portal.css, bar-page): with the
  // name of the project that pays, and without the rest.
  const whole = !!state?.person && !!project && !!found && found.page.frame === "bar" && !project.refusal && !project.lacking[found.page.offered] && !ended;
  useEffect(() => {
    document.body.classList.toggle("bar-page", whole);
  }, [whole]);
  // An own page of a service, by the name of a project that this place did not know yet: by its identifier, which always reaches it.
  const unknown = !!state?.person && !!project && !found && at === pathname && id !== project.id && name === texts.notFound;
  useEffect(() => {
    if (unknown) window.location.replace(pathname.replace(`/p/${id}/`, `/p/${project!.id}/`) + search);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unknown]);

  const home = fixed ? `/p/${id}/${FIXED}` : "/";
  return (
    <>
      <a className="skip" href="#main">{texts.skip}</a>
      <header className="top">
        <div className="wrap">
          <a className="brand" href={home} aria-label={texts.home(title)}><strong>{title}</strong></a>
          <nav aria-label={texts.main}>
            {state?.person && state.platform?.projects && !fixed && (
              <a href={state.platform.projects}><Icon name="proyecto" />{texts.projects.title}</a>
            )}
            {state?.person && !state.platform?.projects && !only && !fixed && (
              <a href="/" aria-current={pathname === "/" ? "page" : undefined}><Icon name="proyecto" />{texts.projects.title}</a>
            )}
            {project && <a href={`/p/${id}/${fixed ? FIXED : ""}`} aria-current={match(PROJECT, at) ? "page" : undefined}><Icon name="chat" />{texts.services.title}</a>}
            {project && <a href={`/p/${id}/jobs/${fixed ? FIXED : ""}`} aria-current={match(JOBS, at) ? "page" : undefined}><Icon name="cola" />{texts.jobs.title}</a>}
            {project && state?.person && state.platform?.project && !fixed && (
              <a href={state.platform.project.replace("{project}", encodeURIComponent(project.uid || project.id))}><Icon name="clave" />{texts.platformProject}</a>
            )}
          </nav>
          <div className="user">
            {whole && <span className="who">{texts.pays(project.name)}</span>}
            <LanguageSelect />
            <ThemeButton />
            {state?.person && (
              <>
                <span className="who">{state.person.name}</span>
                <form method="post" action="/sign-out" className="inline" onSubmit={forget}>
                  <input type="hidden" name="csrfmiddlewaretoken" value={csrf} />
                  <button type="submit" className="icon-btn" title={texts.leave} aria-label={texts.leave}><Icon name="salir" /></button>
                </form>
              </>
            )}
          </div>
        </div>
      </header>
      <main id="main" className="portal wrap">
        {ended && <p className="error" role="alert">{texts.ended} <button type="button" onClick={() => window.location.reload()}>{texts.signIn.button}</button></p>}
        {state?.person && project && !whole && <Payer projects={only || fixed ? [] : state.projects} project={project} pathname={at} />}
        {content}
      </main>
    </>
  );
}

function SignIn({ how, back }: { how: SignedOut["sign_in"]; back: string }) {
  const [error, setError] = useState(new URLSearchParams(window.location.search).has("error") ? texts.signIn.failed : "");
  async function enter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password"));
    try {
      await postJSON("/sign-in/password", { password });
      // Again from the start: the session has another CSRF token.
      window.location.reload();
    } catch (cause) {
      setError(errorText(cause));
    }
  }
  const given = new URLSearchParams(window.location.search);
  // Who comes from the platform (?enter) has already signed in there: nothing to press. Not after a failure, which would repeat it.
  const comes = how === "keycloak" && given.has("enter") && !given.has("error");
  // Where to come back, without how it was opened: `enter`, and `lang`, which the cookie already has.
  const [path, query = ""] = back.split("?");
  const kept = query.split("&").filter((part) => part && !/^(enter|lang)(=|$)/.test(part)).join("&");
  const next = path === "/" || !kept ? path : `${path}?${kept}`;
  const through = `/sign-in/authenticate/?next=${encodeURIComponent(next)}`;
  useEffect(() => {
    if (comes) window.location.replace(through);
  }, [comes, through]);
  if (comes) return <p>{texts.loading}</p>;
  return (
    <>
      <h1>{texts.signIn.title}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {how === "keycloak" ? (
        <><p>{texts.signIn.keycloak}</p><p><a className="button" href={through}>{texts.signIn.button}</a></p></>
      ) : (
        <form onSubmit={enter}>
          <Field id="password" label={texts.signIn.password} help={texts.signIn.passwordHelp}>
            <input id="password" name="password" type="password" autoComplete="current-password" required aria-describedby="password_helptext" />
          </Field>
          <p><button type="submit">{texts.signIn.button}</button></p>
        </form>
      )}
    </>
  );
}

/** Each one reads first what is theirs; and that of the project, if it is the one that ends first. In a personal project there is only one. */
export function leftOf(limit: Limit, personal: boolean): string {
  const say = (credit: Credit, whose?: "person" | "project") => texts.left(credit.limit_remaining ?? credit.limit, credit.limit, credit.limit_reset, whose);
  if (personal || !limit.of || limit.of === "key") return say(limit);
  if (limit.of === "person") return say(limit, "person");
  return limit.own ? `${say(limit.own, "person")}. ${say(limit, "project")}` : say(limit, "project");
}

/** The project that pays, on every page of a project, with what is left of its limit. `projects`: those that may be chosen instead,
 * which open the same page; none, if there is nothing to choose. */
function Payer({ projects, project, pathname }: { projects: Project[]; project: Project; pathname: string }) {
  const left = project.limit && leftOf(project.limit, project.personal);
  if (projects.length < 2) return <p className="help">{texts.payer}: <strong>{project.name}</strong>{left && <>. {left}</>}</p>;
  return (
    <div className="field">
      <label htmlFor="payer">{texts.payer}</label>
      <select id="payer" value={project.id} aria-describedby={left ? "payer_helptext" : undefined}
        onChange={(e) => go(pathname.replace(/^\/p\/[^/]+/, `/p/${e.target.value}`))}>
        {projects.map((p) => <option key={p.id} value={p.id} disabled={!!p.refusal}>{p.name}</option>)}
      </select>
      {left && <p className="help" id="payer_helptext">{left}</p>}
    </div>
  );
}

function Projects({ state, refresh }: { state: SignedIn; refresh: () => Promise<void> }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  // What one order has said stays until the next one; the keys that were forgotten are said once by the server.
  const [gone] = useState(state.gone);
  const order = useCallback(async (does: () => Promise<string>) => {
    setBusy(true);
    try {
      const text = await does();
      await refresh();
      setMessages([{ kind: "success", text }]);
    } catch (cause) {
      setMessages([{ kind: "error", text: errorText(cause) }]);
    } finally {
      setBusy(false);
    }
  }, [refresh]);
  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const key = String(new FormData(form).get("key"));
    form.reset();                   // whatever happens, the key does not stay on the page
    void order(async () => texts.key.added((await postJSON<Project>("/frame/keys", { key })).name));
  }
  return (
    <>
      <h1>{texts.projects.title}</h1>
      <p className="lead">{texts.projects.lead}</p>
      <Messages messages={[...messages, ...gone.map((name): Message => ({ kind: "warning", text: texts.projects.gone(name) }))]} />
      {state.projects.length === 0 ? <p>{state.gives_keys ? texts.projects.none : texts.projects.noneThere}</p> : (
        <ul className="service-buttons">
          {state.projects.map((p) => (
            <li key={p.id}>
              <Tile href={p.refusal ? "" : `/p/${p.id}/`} name={p.name} open={texts.projects.open} refusal={p.refusal}>
                {p.personal ? texts.projects.personal : texts.projects.shared}
                {p.limit && <>. {leftOf(p.limit, p.personal)}</>}
              </Tile>
              {state.gives_keys && <button type="button" className="link" disabled={busy} aria-label={texts.projects.removeLabel(p.name)}
                onClick={() => void order(async () => {
                  await postJSON(`/frame/keys/${p.id}`, undefined, "DELETE");
                  return texts.projects.removed(p.name);
                })}>{texts.projects.remove}</button>}
            </li>
          ))}
        </ul>
      )}
      {state.gives_keys && <>
        <h2>{texts.key.title}</h2>
        <p>{texts.key.lead}{state.keys_url && <>{" "}<a href={state.keys_url} target="_blank" rel="noopener">{texts.key.where}</a></>}</p>
        <form onSubmit={add} autoComplete="off">
          <Field id="key" label={texts.key.label}>
            <input id="key" name="key" type="password" autoComplete="off" required spellCheck={false} />
          </Field>
          <p><button type="submit" disabled={busy}>{texts.key.button}</button></p>
        </form>
      </>}
    </>
  );
}

/** What may be opened, or, without an address, why it may not (`refusal`, or that it has nothing to open). */
function Tile({ href, name, open, refusal, children }: { href: string; name: string; open: string; refusal: string; children: ReactNode }) {
  const inside = <><strong>{name}</strong><span className="tile-text">{children}</span></>;
  return href ? <a className="service-button" href={href}>{inside}<span className="tile-link">{open} <Icon name="flecha" /></span></a>
    : <span className="service-button">{inside}{refusal ? <span className="tile-text">{refusal}</span> : <span className="tile-note">{texts.services.onlyApi}</span>}</span>;
}

/** How the service of a page is. What is worse is seen by who can tell an administrator. */
function Availability({ service, manages }: { service?: Service; manages: boolean }) {
  return (
    <>
      {service?.state === "stopped" && <p className="warning-note" role="status">{service.notice}</p>}
      {manages && !!service?.worse?.length && (
        <p className="warning-note" role="status"><strong>{texts.services.worse}</strong> {service.worse.join(" ")} {texts.services.worseWho}</p>
      )}
    </>
  );
}

function Services({ services, project }: { services: Service[]; project: Project }) {
  return (
    <>
      <h1>{texts.services.title}</h1>
      <ul className="service-buttons">
        {services.filter((service) => !project.withheld?.includes(service.id) && (service.state !== "missing" || project.manages)).map((service) => {
          const page = service.pages.find((p) => match(p.path, addressOf(p, project.id)) && !addressOf(p, project.id).includes(":"));
          const lacking = project.lacking[service.id] || (service.state === "missing" ? service.notice! : "");
          const href = page ? addressOf(page, project.id) : (service.own ?? "").replace(":project", project.id);
          return (
            <li key={service.id}>
              <Tile href={lacking ? "" : href} name={service.name} open={texts.services.open} refusal={lacking}>
                {service.note}
                {!lacking && service.state === "stopped" && <span className="warning-note" style={UNDER}>{service.notice}</span>}
                {!lacking && project.manages && !!service.worse?.length && <span className="warning-note" style={UNDER}>{texts.services.worse} {service.worse.join(" ")}</span>}
              </Tile>
            </li>
          );
        })}
      </ul>
    </>
  );
}
