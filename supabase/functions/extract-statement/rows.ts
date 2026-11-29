export type StatementRow = { date: string; amount: string; description: string };

const leadingDate = /^(\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}\/\d{4})\s+(.+)$/;
const amountPattern = String.raw`\$?(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}`;
const rowEnding = new RegExp(`^(.+?)\\s+(${amountPattern})(?:\\s+DR)?$`, 'i');
const unsupported = new RegExp(`(?:^|\\s)(?:[-+]\\s*${amountPattern}|\\(${amountPattern}\\)|${amountPattern}\\s*CR)(?:\\s|$)`, 'i');
const summary = /^(?:opening|closing|previous|available|running|ending) balance\b/i;
const extraAmount = new RegExp(`(?:^|\\s)${amountPattern}$`);
const foreignCurrency = /(?:^|\s)(?:A\$|C\$|CA\$|AU\$|CAD|AUD|EUR|GBP|JPY|CHF|[€£¥])\s*$/i;

function normalizeDate(value: string) {
  const [month, day, year] = value.split('/');
  const iso = year ? year + '-' + month.padStart(2, '0') + '-' + day.padStart(2, '0') : value;
  const date = new Date(iso + 'T00:00:00Z');
  return !iso.startsWith('0000') && Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === iso ? iso : '';
}

export function parseStatementPages(pages: string[]) {
  const rows: StatementRow[] = [];
  let skipped = 0;
  for (const page of pages) {
    for (const line of page.split('\n')) {
      const fields = leadingDate.exec(line.trim());
      if (!fields) {
        if (/^\s*\d{1,2}\/\d{1,2}\s/.test(line)) skipped += 1;
        continue;
      }
      const date = normalizeDate(fields[1]);
      const match = rowEnding.exec(fields[2]);
      if (!date || !match || unsupported.test(fields[2]) || summary.test(fields[2])
        || extraAmount.test(match[1]) || foreignCurrency.test(match[1])) {
        skipped += 1;
        continue;
      }
      const amount = match[2].replace(/[$,]/g, '');
      const description = match[1].trim();
      if (/^0+\.00$/.test(amount) || amount.split('.')[0].length > 12 || description.length > 250) {
        skipped += 1;
        continue;
      }
      rows.push({ date, description, amount });
      if (rows.length > 250) return null;
    }
  }
  return { rows, skipped };
}
