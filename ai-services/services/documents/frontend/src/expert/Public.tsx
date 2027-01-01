// What is public of an expert: whether it is asked for or approved, the webs that can embed
// it, and the approval of the administration (docs/design/documents.md, 7).
import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { useApp } from "../app/context";
import * as experts from "./manage";
import { Form } from "../forms/Form";
import type { ManageData } from "./types";
import { Button, Notice, Section } from "../forms/ui";
import { t } from "../texts";

function Code({ label, code }: { label: string; code: string }) {
  const [copied, setCopied] = useState(false);
  // The "Copiado" mark goes back after a moment; its timer is cleared if the page goes first.
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">{label}</span>
        <Button kind="ghost" onClick={async () => { try { await navigator.clipboard.writeText(code); setCopied(true); clearTimeout(timer.current); timer.current = setTimeout(() => setCopied(false), 1500); } catch { /* no clipboard */ } }}>
          {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />} {copied ? t("Copied") : t("Copy")}
        </Button>
      </div>
      <pre className="overflow-x-auto rounded-lg bg-surface-tertiary p-3 text-xs" aria-label={label}><code>{code}</code></pre>
    </div>
  );
}

export function Public({ data, onChange }: { data: ManageData; onChange: (data: ManageData) => void }) {
  const { boot } = useApp();
  const { assistant } = data;
  const [failed, setFailed] = useState("");
  const decide = async (decision: "approve" | "reject") => {
    setFailed("");
    try {
      await experts.decidePublic(assistant.id, decision);
      onChange(await experts.manageData(boot));
    } catch (e) {
      setFailed(e instanceof ApiError ? e.message : t("The decision could not be saved."));
    }
  };
  const state = assistant.publicApproved
    ? t("Approved by the administration: what is public can be read and asked without an account.")
    : assistant.publicRequested
      ? t("Asked for: the administration has to approve it. Until then, only the members of the project see what is public.")
      : t("Not asked for. To ask for it, make some documents public, or the default visibility in «Settings».");
  return (
    <div className="flex flex-col gap-4">
      <Section title={t("What is public")}>
        <Notice tone={assistant.publicApproved ? "ok" : "info"}>{state}</Notice>
        {data.staff ? (
          <div className="mt-3 flex gap-2">
            <Button kind="primary" onClick={() => decide("approve")}>{t("Approve what is public")}</Button>
            <Button onClick={() => decide("reject")}>{t("Reject")}</Button>
          </div>
        ) : null}
        {failed ? <div className="mt-2"><Notice tone="error">{failed}</Notice></div> : null}
      </Section>
      {data.embed ? (
        <Section title={t("To embed it")}>
          <p className="mb-3 text-sm text-text-secondary">
            {t("It only works in the websites that are allowed, without an account and with what is public. In full screen, with a frame; or with a floating button that opens it small, with «Enlarge». You can give the theme (?theme=light or dark) and a first question (?q=…).")}
          </p>
          <div className="flex flex-col gap-3">
            <Code label={t("In full screen")} code={`<iframe src="${data.embed.iframe}"\n        style="position:fixed; inset:0; width:100%; height:100%; border:0"\n        allow="clipboard-write; fullscreen" title="${assistant.name}"></iframe>`} />
            <Code label={t("With a floating button")} code={`<script src="${data.embed.script}" defer></script>`} />
          </div>
          <p className="mt-4 mb-1 text-sm font-medium">{t("Preview")}</p>
          <iframe src={data.embed.iframe} title={t("Preview of {0} embedded", assistant.name)} className="h-[480px] w-full rounded-xl border border-border-light" />
        </Section>
      ) : assistant.publicApproved ? (
        <Notice>{t("To embed it, add below the websites that can do it.")}</Notice>
      ) : null}
      <Section title={t("Websites that can embed it")}>
        <Form fields={data.form} only={["embed_origins", "embed_members"]} submit={t("Save")} saved={t("Saved.")}
              validate={(values) => experts.checkSettings(assistant.id, values)}
              onSubmit={async (values) => {
                await experts.saveSettings(assistant.id, { ...Object.fromEntries(data.form.map((f) => [f.name, f.value])), ...values });
                onChange(await experts.manageData(boot));
              }} />
      </Section>
    </div>
  );
}
