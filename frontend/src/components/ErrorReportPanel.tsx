import { useMemo, useState } from 'react';
import { AlertTriangle, Check, Clipboard, ExternalLink, X } from 'lucide-react';
import {
  buildIssueBody,
  buildIssueLink,
  formatConsoleEntries,
  getConsoleEntries,
  redactSecrets,
  type ErrorReportInput,
} from '../lib/errorReport';

interface Props {
  report: ErrorReportInput;
  onDismiss?: () => void;
}

/**
 * Shows a clear cause for an Ultron error with one-click copy / GitHub issue.
 * Browser console errors are only included after the user ticks the box.
 */
export function ErrorReportPanel({ report, onDismiss }: Props) {
  const [includeConsole, setIncludeConsole] = useState(false);
  const [copied, setCopied] = useState(false);
  const consoleEntries = useMemo(() => getConsoleEntries(), [report]);
  const body = useMemo(
    () => buildIssueBody(report, { consoleEntries, includeConsole }),
    [report, consoleEntries, includeConsole],
  );
  // The panel shows the same text the report sends, so it is redacted the same way:
  // anything visible can end up in a screenshot of a public issue.
  const shown = useMemo(
    () => ({
      message: redactSecrets(report.message),
      cause: report.cause ? redactSecrets(report.cause) : undefined,
      steps: report.steps?.map((s) => redactSecrets(s)),
      error: report.error ? redactSecrets(report.error) : undefined,
    }),
    [report],
  );

  async function copyDetails() {
    try {
      await navigator.clipboard.writeText(body);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard may be blocked; the issue link still works */
    }
  }

  // The link carries a shortened body: a long error plus the console box makes a URL
  // GitHub refuses, so the essentials go in the link and the full text stays here.
  const issue = useMemo(
    () => buildIssueLink(report, { consoleEntries, includeConsole }),
    [report, consoleEntries, includeConsole],
  );

  return (
    <div
      role="alert"
      className="jv-error rounded-xl border p-3 text-sm my-2"
      style={{ borderColor: 'rgba(220,38,38,0.4)', background: 'rgba(220,38,38,0.06)' }}
    >
      <div className="flex items-start gap-2">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" style={{ color: 'var(--color-error)' }} />
        <div className="flex-1 min-w-0">
          <p className="font-medium" style={{ color: 'var(--color-text)' }}>
            {shown.message}
          </p>
          {shown.cause && (
            <p className="mt-1" style={{ color: 'var(--color-text-secondary)' }}>
              Cause: {shown.cause}
            </p>
          )}
          {shown.steps && shown.steps.length > 0 && (
            <ul className="mt-1 list-disc pl-5" style={{ color: 'var(--color-text-secondary)' }}>
              {shown.steps.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          )}
          {shown.error && (
            <pre
              className="mt-2 p-2 rounded overflow-auto max-h-32 text-xs"
              style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-secondary)' }}
            >
              {shown.error}
            </pre>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={copyDetails}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-xs cursor-pointer"
              style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
            >
              {copied ? <Check size={13} /> : <Clipboard size={13} />}
              {copied ? 'Copied' : 'Copy details'}
            </button>
            <a
              href={issue.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-xs"
              style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
            >
              <ExternalLink size={13} /> Report as GitHub issue
            </a>
            {issue.shortened && (
              <span className="text-[11px]" style={{ color: 'var(--color-text-secondary)' }}>
                The issue gets the essentials (GitHub refuses very long links); “Copy details” has
                everything.
              </span>
            )}
            <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer" style={{ color: 'var(--color-text-secondary)' }}>
              <input
                type="checkbox"
                checked={includeConsole}
                onChange={(e) => setIncludeConsole(e.target.checked)}
              />
              Include browser console errors ({consoleEntries.length})
            </label>
          </div>
          {includeConsole && (
            <pre
              className="mt-2 p-2 rounded overflow-auto max-h-40 text-[11px]"
              style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-secondary)' }}
            >
              {redactSecrets(formatConsoleEntries(consoleEntries)).slice(0, 4000)}
            </pre>
          )}
        </div>
        {onDismiss && (
          <button type="button" onClick={onDismiss} aria-label="Dismiss" className="shrink-0 cursor-pointer">
            <X size={15} style={{ color: 'var(--color-text-secondary)' }} />
          </button>
        )}
      </div>
    </div>
  );
}
