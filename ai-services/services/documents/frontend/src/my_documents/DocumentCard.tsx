// A document of «My documents» in the centre, instead of a chat (docs/design/documents-service.md, 3.1): what it is
// about, its summary, its reading card, its doubts (each one opens its page in the viewer) and its actions: review it,
// download its original, delete it. The viewer, on the right, is that of the experts.
import { useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { useApp } from "../app/context";
import { navigate } from "../app/router";
import { useLoad } from "../app/useFetch";
import { Markdown } from "../chat/Markdown";
import { Badge, Button, Confirm, Notice, Section } from "../forms/ui";
import { again, documentInfo, removeDocument, type DocumentInfo, type Reference } from "./api";
import { ToExpert } from "./ToExpert";
import { t } from "../texts";

const CARD: [string, string][] = [
  ["objetivo", t("Question or goal")], ["metodo", t("Method")], ["datos", t("Data or sample")],
  ["resultados", t("Main results")], ["limitaciones", t("Limitations")],
];

function authors(work: Reference, most = 3): string {
  const names = (work.authors ?? []).map((a) => a.family || a.given).filter(Boolean);
  return names.length > most ? `${names.slice(0, most).join(", ")} et al.` : names.join(", ");
}

function Doi({ doi }: { doi?: string }) {
  return doi ? <a href={`https://doi.org/${doi}`} target="_blank" rel="noopener noreferrer" className="underline">doi:{doi}</a> : null;
}

/** A reference in a line: its authors, its year, its title, where it was published and its DOI. */
function Work({ work }: { work: Reference }) {
  const who = authors(work);
  return (
    <>
      {who ? `${who}${work.year ? ` (${work.year})` : ""}. ` : work.year ? `(${work.year}). ` : ""}
      {work.title ? <span className="font-medium">{work.title}</span> : <span>{work.raw}</span>}
      {work.container ? <>. <i>{work.container}</i></> : null}
      {work.doi ? <>. <Doi doi={work.doi} /></> : null}
    </>
  );
}

function at(doc: DocumentInfo, page: number | null | undefined): string {
  return page ? `${doc.url}?p=${page}` : doc.url;
}

/** `team`: it is of the team, whose owners and editors all may do with it what its person does with one of their own. */
export function DocumentCard({ api, base, id, project, collection, team = false, onRemoved }: {
  api: string; base: string; id: number; project: string; collection: string; team?: boolean; onRemoved: () => void;
}) {
  const { data: doc, error } = useLoad(() => documentInfo(api, base, id), String(id));
  const [removing, setRemoving] = useState(false);
  const [redoing, setRedoing] = useState(false);
  const [toExpert, setToExpert] = useState<"expert" | "notebook" | null>(null);
  const { boot } = useApp();
  const [problem, setProblem] = useState("");
  if (error) return <Notice tone="error">{error.message}</Notice>;
  if (!doc) return <p className="text-text-secondary">{t("Loading…")}</p>;
  const open = (page?: number | null) => navigate(at(doc, page));
  const order = async (mode: "ai" | "rebuild", fields: Record<string, string>) => {
    setProblem("");
    try {
      const made = await again(mode, { documents: String(doc.id), ...fields });
      navigate(`${base}?lote=${made.id}`);
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : t("It could not be ordered."));
    }
  };
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="min-w-0 break-words text-lg font-semibold">{doc.title}</h1>
        <Badge tone={doc.doubts.length ? "warn" : "ok"}>{doc.doubts.length ? t("{0} doubts", doc.doubts.length) : t("no doubts")}</Badge>
      </div>
      <p className="text-sm text-text-secondary">{doc.pages ? `${t("{0} pages", doc.pages)} · ` : ""}{doc.kind.toUpperCase()}
        {team ? ` · ${doc.by ? t("Of the team, uploaded by {0}", doc.by) : t("Of the team")}` : ""}
        {doc.correctedBy ? ` · ${t("The last correction, by {0}", doc.correctedBy)}` : ""}</p>
      {doc.header ? (
        <p className="text-sm">
          {[authors(doc.header, 5), doc.header.year, doc.header.container].filter(Boolean).join(" · ")}
          {doc.header.doi ? <> · <Doi doi={doc.header.doi} /></> : null}
          {doc.header.open_access && doc.header.oa_url ? <> · <a href={doc.header.oa_url} target="_blank" rel="noopener noreferrer" className="underline">{t("open access")}</a></> : null}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => open()}>{t("See the document")}</Button>
        {doc.review ? (
          <a href={doc.review} onClick={(e) => { e.preventDefault(); navigate(doc.review); }}
             className="rounded-full border border-border-medium px-3 py-1.5 text-sm hover:bg-surface-hover">{t("Review the conversion")}</a>
        ) : null}
        {doc.original ? <a href={doc.original} className="rounded-full border border-border-medium px-3 py-1.5 text-sm hover:bg-surface-hover">{t("Download the original")}</a> : null}
        {/* Who converted it has it in their batch; the others of the team, here. */}
        {team ? <Button onClick={() => void order("rebuild", { summary: "false", card: "false" })}>{t("Download with the corrections")}</Button> : null}
        {doc.summary || doc.card ? <Button onClick={() => setRedoing(true)}>{t("Make the summary again")}</Button> : null}
        <Button onClick={() => setToExpert("expert")}>{t("Add to an expert…")}</Button>
        {boot.features.notebooks ? <Button onClick={() => setToExpert("notebook")}>{t("Add to a notebook…")}</Button> : null}
        <Button kind="danger" onClick={() => setRemoving(true)}>{t("Delete")}</Button>
      </div>
      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {doc.summary ? (
        <Section title={t("What it is about")}>
          <div className="prose-chat text-sm"><Markdown text={doc.summary} /></div>
        </Section>
      ) : null}
      {doc.card ? (
        <Section title={t("Reading card")}>
          <table className="w-full text-left text-sm">
            <tbody>
              {CARD.map(([key, label]) => {
                const value = doc.card?.[key] ?? {};
                return (
                  <tr key={key} className="border-t border-border-light align-top">
                    <th className="py-1.5 pr-3 font-medium">{label}</th>
                    <td className="py-1.5">{value.valor || t("Not stated")}
                      {value.pagina ? <> <button type="button" className="text-xs underline" onClick={() => open(value.pagina)}>{t("(page {0})", value.pagina)}</button></> : null}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Section>
      ) : null}
      {doc.references.length ? (
        <Section title={t("References ({0})", doc.references.length)}>
          <details>
            <summary className="cursor-pointer text-sm text-text-secondary">{t("The ones that the reading has found, not checked: review the important ones")}</summary>
            <ol className="mt-2 flex list-decimal flex-col gap-1 pl-5 text-sm">
              {doc.references.map((work, i) => <li key={i}><Work work={work} /></li>)}
            </ol>
          </details>
        </Section>
      ) : null}
      {doc.doubts.length ? (
        <Section title={t("To review")}>
          <ul className="flex flex-col gap-1 text-sm">
            {doc.doubts.map((d, i) => (
              <li key={i}>
                {d.page ? <button type="button" className="mr-1 underline" onClick={() => open(d.page)}>{t("page {0}", d.page)}</button> : null}
                {d.reason}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {toExpert ? <ToExpert kind={toExpert} project={project} from={collection} documents={[doc.id]} onClose={() => setToExpert(null)} /> : null}
      <Confirm open={redoing} title={t("Make the summary again?")} action={t("Make again")} onCancel={() => setRedoing(false)}
               onConfirm={() => {
                 setRedoing(false);
                 void order("ai", { summary: "true", card: doc.card ? "true" : "false" });
               }}>
        {t("The AI makes the summary{0} again from the text as it is now, with your corrections. What the model uses is charged, as in a batch.", doc.card ? t(" and the reading card") : "")}
      </Confirm>
      <Confirm open={removing} title={t("Delete «{0}»?", doc.title)} action={t("Delete")} kind="danger" onCancel={() => setRemoving(false)}
               onConfirm={async () => {
                 setRemoving(false);
                 try {
                   await removeDocument(api, doc.id);
                   onRemoved();
                 } catch (e) {
                   setProblem(e instanceof ApiError ? e.message : t("It could not be deleted."));
                 }
               }}>
        {team && doc.by ? `${t("{0} uploaded it.", doc.by)} ` : ""}
        {team ? t("Its original, its conversion and what the AI made are deleted, for the whole team. This cannot be undone.")
          : t("Its original, its conversion and what the AI made are deleted. This cannot be undone.")}
      </Confirm>
    </div>
  );
}
