// What is seen when the app breaks, instead of a blank screen (docs/design/error-monitoring.md, 4.4): the code
// of the error and «Report this problem». The error goes to GlitchTip, if it is on.
import { Component, type ErrorInfo, type ReactNode } from "react";
import { report, reportUrl } from "@queve/ui-kit/errors";
import { t } from "../texts";

interface Props {
  children: ReactNode;
  service?: string;
  expert?: string;
  /** Where to report it (boot.reportUrl); null: nowhere, and no link is painted. */
  form?: string | null;
}

export class ErrorBoundary extends Component<Props, { failed: boolean; code: string }> {
  state = { failed: false, code: "" };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    const code = report(Object.assign(error, { componentStack: info.componentStack }));
    this.setState({ code });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    const { code } = this.state;
    return (
      <main id="main" role="alert" className="mx-auto max-w-xl p-6 text-text-primary">
        <h1 className="mb-2 text-xl font-semibold">{t("Something has failed")}</h1>
        <p className="mb-3 text-text-secondary">
          {t("This screen could not be shown. Reload the page to try again.")}
          {code ? <> {t("The error has been recorded with the code")} <code>{code.slice(0, 8)}</code>.</> : null}
        </p>
        {this.props.form === null ? null : (
          <p>
            <a className="underline" target="_blank" rel="noopener"
               href={reportUrl({ service: this.props.service, expert: this.props.expert }, this.props.form)}>{t("Report this problem")}</a>
          </p>
        )}
      </main>
    );
  }
}
