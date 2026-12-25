import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { ErrorReportInput } from '../lib/errorReport';
import { ErrorReportPanel } from './ErrorReportPanel';

const show = (report: Partial<ErrorReportInput> = {}) =>
  renderToStaticMarkup(<ErrorReportPanel report={{ message: 'Model failed', ...report }} />);

describe('ErrorReportPanel', () => {
  it('redacts the error it puts on screen', () => {
    const html = show({
      message: 'Model failed for elton@example.com',
      error: 'GET https://api.example.com/v1/chat?key=sk_live_abcdef failed',
    });

    expect(html).not.toContain('sk_live_abcdef');
    expect(html).not.toContain('elton@example.com');
    expect(html).toContain('&lt;redacted&gt;');
    expect(html).toContain('GET https://api.example.com/v1/chat?key='); // the cause still reads
  });

  // The HUD is always dark; the theme tokens the panel uses are not, so the panel
  // carries the class the page's own colours are scoped to.
  it('wears the HUD colour class', () => {
    expect(show()).toContain('jv-error');
  });
});
