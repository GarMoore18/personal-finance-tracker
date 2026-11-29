import type { SupabaseClient } from '@supabase/supabase-js';
import type { ImportSource } from './expenseImport';

type StatementResponse = { issue: string } | {
  rows: { date: string; amount: string; description: string }[];
  skipped: number;
};

export async function readStatement(client: SupabaseClient, owner: string, file: File): Promise<
  { source: ImportSource; skipped: number } | { issue: string; retainedPath?: string }
> {
  if (!file.size || file.size > 2 * 1024 * 1024) return { issue: 'Choose a PDF statement up to 2 MB.' };
  const bucket = client.storage.from('ledger-statements');
  const path = owner + '/' + crypto.randomUUID() + '.pdf';
  try {
    const { error: uploadError } = await bucket.upload(path, file, { contentType: 'application/pdf', cacheControl: '0' });
    if (uploadError) throw uploadError;
    const { data, error } = await client.functions.invoke<StatementResponse>('extract-statement', { body: { path } });
    if (error || !data) throw error;
    if ('issue' in data) return data;
    return {
      skipped: data.skipped,
      source: {
        header: ['Date', 'Amount', 'Description', 'Category'],
        rows: data.rows.map(({ date, amount, description }, index) => ({
          id: crypto.randomUUID(), number: index + 1, cells: [date, amount, description, ''],
        })),
      },
    };
  } catch {
    const removed = await removeStatement(client, path);
    return {
      issue: 'Could not extract this statement. Try again or use a CSV export.',
      retainedPath: removed ? undefined : path,
    };
  }
}

export async function removeStatement(client: SupabaseClient, path: string) {
  try {
    return !(await client.storage.from('ledger-statements').remove([path])).error;
  } catch {
    return false;
  }
}
