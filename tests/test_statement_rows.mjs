import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseStatementPages } from '../supabase/functions/extract-statement/rows.ts';

test('reads ISO and US dates, USD amounts, and debit markers across pages', () => {
  const result = parseStatementPages([
    'Statement header\n2024-02-29 TRAIN TICKET $15.50\n2024-02-29 BALANCE FITNESS 2.75',
    '3/1/2024 ANNUAL FEE $1,010.50 DR\nPage 2 of 2',
  ]);
  assert.deepEqual(result, { skipped: 0, rows: [
    { date: '2024-02-29', description: 'TRAIN TICKET', amount: '15.50' },
    { date: '2024-02-29', description: 'BALANCE FITNESS', amount: '2.75' },
    { date: '2024-03-01', description: 'ANNUAL FEE', amount: '1010.50' },
  ] });
});

test('counts unsupported dates, credits, multiple amount columns, and balance lines', () => {
  const lines = [
    '2025-02-29 MISSING LEAP DATE $1.00',
    '02/29 YEAR MISSING $1.00',
    '2024-02-29 MERCHANT $1.00 CR',
    '2024-02-29 MERCHANT ($1.00)',
    '2024-02-29 MERCHANT - $1.00',
    '2024-02-29 MERCHANT $1.00 $100.00',
    '2024-02-29 Opening balance $100.00',
    '2024-02-29 Not USD CAD 10.00',
    '2024-02-29 Zero 0.00',
  ];
  assert.deepEqual(parseStatementPages([lines.join('\n')]), { rows: [], skipped: lines.length });
});

test('rejects a report above the supported candidate limit', () => {
  const line = '2024-02-29 MERCHANT $1.00\n';
  assert.equal(parseStatementPages([line.repeat(250)]).rows.length, 250);
  assert.equal(parseStatementPages([line.repeat(251)]), null);
});
