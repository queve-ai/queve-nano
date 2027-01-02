// The errors of the app to GlitchTip, with the SDK of Sentry, through the tunnel of the portal
// (docs/design/error-monitoring.md, 4.4 and 4.5), and «Report a problem» with what the app knows.
// Nothing starts without the configuration that the portal puts in the boot (only with its DSN). The same
// options as the templates of the portal (portal/static/errors.js): keep them equal.
import * as Sentry from "@sentry/react";
import type { Breadcrumb, ErrorEvent } from "@sentry/react";
import { t } from "./texts";

export interface ErrorsConfig {
  dsn: string;
  release: string;
  environment: string;
  tunnel: string;
}

const QUERY = /\?.*$/;
const MAX = 200;
/** The integrations that are off: the sessions, and the console (its lines may be content). */
export const NOT_WANTED = ["BrowserSession", "Console"];

/** Every key of the v11, explicit: its defaults collect identity, cookies, headers, bodies and parameters. */
export const DATA_COLLECTION = {
  userInfo: false,
  cookies: false,
  httpHeaders: { request: false, response: false },
  httpBodies: [],
  urlQueryParams: false,
  graphQL: { document: false, variables: false },
  genAI: { inputs: false, outputs: false },
  mcp: { inputs: false, outputs: false },
  databaseQueryData: false,
  queues: false,
  stackFrameVariables: false,
  frameContextLines: 5,
} satisfies Required<NonNullable<Parameters<typeof Sentry.init>[0]>["dataCollection"]>;

function short<T>(value: T): T | string {
  return typeof value === "string" && value.length > MAX ? t("[filtered] ({0} characters)", value.length) : value;
}

/** The last filter of every event before it leaves: no request data, no identity, no long strings (content). */
export function scrub(event: ErrorEvent): ErrorEvent {
  if (event.request) {
    delete event.request.cookies;
    delete event.request.headers;
    delete event.request.data;
    delete event.request.query_string;
    if (event.request.url) event.request.url = event.request.url.replace(QUERY, "");
  }
  event.user = event.user?.id ? { id: event.user.id } : {};
  if (event.message) event.message = String(short(event.message));
  event.exception?.values?.forEach((value) => {
    if (value.value) value.value = String(short(value.value));
  });
  if (event.extra) Object.keys(event.extra).forEach((key) => { event.extra![key] = short(event.extra![key]); });
  return event;
}

/** Only the navigation and the calls to the server, without parameters; never the console nor the clicks. */
export function keepBreadcrumb(crumb: Breadcrumb): Breadcrumb | null {
  if (!["navigation", "fetch", "xhr"].includes(crumb.category ?? "")) return null;
  if (crumb.data) {
    for (const key of ["url", "from", "to"]) {
      if (typeof crumb.data[key] === "string") crumb.data[key] = (crumb.data[key] as string).replace(QUERY, "");
    }
  }
  return crumb;
}

export function options(config: ErrorsConfig): Parameters<typeof Sentry.init>[0] {
  return {
    dsn: config.dsn,
    tunnel: config.tunnel,
    release: config.release,
    environment: config.environment,
    tracesSampleRate: 0,
    // Without the sessions of «release health»: they leave without beforeSend, with the identity of the person.
    integrations: (defaults) => defaults.filter((integration) => !NOT_WANTED.includes(integration.name)),
    dataCollection: DATA_COLLECTION,
    beforeSend: scrub,
    beforeBreadcrumb: keepBreadcrumb,
    ignoreErrors: ["ResizeObserver loop", "AbortError", "Non-Error promise rejection captured", /extension:\/\//],
  };
}

let started = false;

export function start(config: ErrorsConfig | null | undefined): boolean {
  if (!config?.dsn || started) return started;
  Sentry.init(options(config));
  started = true;
  return true;
}

/** An error that the app handles but must still be seen (a 5xx, no answer): its event, or "". */
export function report(error: unknown): string {
  return started ? Sentry.captureException(error) : "";
}

export function lastEventId(): string {
  return started ? (Sentry.lastEventId() ?? "") : "";
}

// The identifiers of the last requests that failed (X-Request-Id), which the report carries.
const recent: string[] = [];

export function rememberFailure(requestId: string): void {
  if (!requestId) return;
  recent.push(requestId);
  if (recent.length > 10) recent.shift();
}

export function recentFailures(): string[] {
  return [...recent];
}

/** The address of «Report a problem» with what the app knows, if the form is that of the portal; that of another
 *  manager of the incidents, as it is. */
export function reportUrl(context: { service?: string; expert?: string; project?: string; requestId?: string } = {},
                          form = "/report/"): string {
  if (!form.startsWith("/")) return form;
  const query = new URLSearchParams();
  query.set("service", context.service ?? "experts");
  query.set("page", window.location.pathname);
  if (context.project) query.set("project", context.project);
  if (context.expert) query.set("expert", context.expert);
  if (context.requestId) query.set("request_id", context.requestId);
  const failures = recentFailures().filter((id) => id !== context.requestId);
  if (failures.length) query.set("failures", failures.join(","));
  const event = lastEventId();
  if (event) query.set("event_id", event);
  return `${form}?${query.toString()}`;
}
