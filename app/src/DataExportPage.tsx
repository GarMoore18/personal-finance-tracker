import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { downloadFile, exportFile, loadExport } from './dataExports';
import type { Dataset, ExportFormat } from './dataExports';
import { localToday } from './financialInputs';
import { Icon } from './Icon';

const datasets = [
  { value: 'expenses', label: 'Expenses', detail: 'All recorded expenses' },
  { value: 'accounts', label: 'Account balances', detail: 'Active and archived accounts' },
] as const;
const formats = [
  { value: 'csv', label: 'CSV', detail: 'Plain text' },
  { value: 'xlsx', label: 'Excel', detail: '.xlsx file' },
] as const;

export default function DataExportPage({ client }: { client: SupabaseClient }) {
  const [downloading, setDownloading] = useState(false);
  const [dataset, setDataset] = useState<Dataset>('expenses');
  const [format, setFormat] = useState<ExportFormat>('csv');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const request = useRef<AbortController>(null);

  useEffect(() => () => request.current?.abort(), []);

  async function download(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setDownloading(true);
    setConfirmation('');
    setError('');
    try {
      const data = await loadExport(client, dataset, controller.signal);
      if (!data.rows.length) {
        setConfirmation(dataset === 'accounts' ? 'No accounts to export.' : 'No expenses to export.');
        return;
      }
      const blob = await exportFile(data, format);
      if (controller.signal.aborted) return;
      downloadFile(blob, `ledger-${dataset}-${localToday()}.${format}`);
      setConfirmation('Download ready.');
    } catch {
      if (!controller.signal.aborted) setError('Could not prepare the download. Try again.');
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setDownloading(false);
    }
  }

  return (
    <section className="panel export-panel" aria-label="Download Ledger data">
      <form className="export-form" onSubmit={download}>
        <fieldset className="export-options" disabled={downloading}>
          <legend>Data to export</legend>
          <div className="export-choices">
            {datasets.map(({ value, label, detail }) => (
              <label className="export-choice" key={value}>
                <input type="radio" name="dataset" value={value} checked={dataset === value}
                  aria-labelledby={`export-data-${value}`} aria-describedby={`export-data-detail-${value}`}
                  onChange={() => { setDataset(value); setConfirmation(''); setError(''); }} />
                <span><strong id={`export-data-${value}`}>{label}</strong><small id={`export-data-detail-${value}`}>{detail}</small></span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="export-options" disabled={downloading}>
          <legend>File format</legend>
          <div className="export-choices export-formats">
            {formats.map(({ value, label, detail }) => (
              <label className="export-choice" key={value}>
                <input type="radio" name="format" value={value} checked={format === value}
                  aria-labelledby={`export-format-${value}`} aria-describedby={`export-format-detail-${value}`}
                  onChange={() => { setFormat(value); setConfirmation(''); setError(''); }} />
                <span><strong id={`export-format-${value}`}>{label}</strong><small id={`export-format-detail-${value}`}>{detail}</small></span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="export-submit">
          <button type="submit" disabled={downloading}>
            <Icon name="download" />{downloading ? 'Preparing download…' : format === 'csv' ? 'Download CSV' : 'Download Excel'}
          </button>
          <p className="form-help">Downloads contain your financial records. Store them privately.</p>
        </div>
      </form>
      <div className="export-status" role="status">{confirmation}</div>
      {error && <p className="notice-error" role="alert">{error}</p>}
    </section>
  );
}
