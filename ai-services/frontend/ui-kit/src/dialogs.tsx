// The button and the confirmation in a dialog of the interfaces of queve, in the style of LibreChat (with the tokens of
// the app, src/app/tokens.css).
import * as Dialog from "@radix-ui/react-dialog";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { t } from "./texts";

export type Kind = "primary" | "secondary" | "danger" | "ghost";
const KINDS: Record<Kind, string> = {
  primary: "bg-text-primary text-surface-primary hover:opacity-90",
  secondary: "border border-border-medium bg-surface-primary hover:bg-surface-hover",
  danger: "bg-surface-destructive text-white hover:bg-surface-destructive-hover",
  ghost: "hover:bg-surface-hover",
};

export function Button({ kind = "secondary", className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: Kind }) {
  return (
    <button type="button" {...props}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${KINDS[kind]} ${className}`} />
  );
}

/** A confirmation in a dialog (to remove, to publish…). */
export function Confirm({ open, title, children, action, kind = "primary", busy, onConfirm, onCancel }: {
  open: boolean; title: string; children: ReactNode; action: string; kind?: Kind; busy?: boolean;
  onConfirm: () => void; onCancel: () => void;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={(value) => !value && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 w-[min(460px,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-2xl bg-surface-dialog p-5 text-text-primary shadow-xl">
          <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
          <Dialog.Description asChild><div className="mt-2 text-sm text-text-secondary">{children}</div></Dialog.Description>
          <div className="mt-5 flex justify-end gap-2">
            <Button onClick={onCancel}>{t("Cancel")}</Button>
            <Button kind={kind} onClick={onConfirm} disabled={busy}>{action}</Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
