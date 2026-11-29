import { createClient } from 'npm:@supabase/supabase-js@2.119.2';
import { extractText, getDocumentProxy } from 'npm:unpdf@2.2.3';
import { parseStatementPages } from './rows.ts';

const cors = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'authorization, apikey, content-type, x-client-info',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
};

function json(body: object, status = 200) {
  return Response.json(body, { status, headers: { ...cors, 'Cache-Control': 'no-store' } });
}

function issue(message: string) {
  return json({ issue: message });
}

Deno.serve(async (request) => {
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
  if (request.method !== 'POST') return json({ error: 'Method not allowed' }, 405);

  const authorization = request.headers.get('Authorization');
  if (!authorization?.startsWith('Bearer ')) return json({ error: 'Sign in required' }, 401);
  const client = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_ANON_KEY')!, {
    global: { headers: { Authorization: authorization } },
    auth: { persistSession: false, autoRefreshToken: false },
  });
  const { data: { user }, error: authError } = await client.auth.getUser(authorization.slice(7));
  if (authError || !user) return json({ error: 'Sign in required' }, 401);

  const payload = await request.json().catch(() => null);
  const path = payload?.path;
  if (typeof path !== 'string' || !path.startsWith(user.id + '/')
    || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$/.test(path.slice(user.id.length + 1))) {
    return json({ error: 'Invalid statement path' }, 403);
  }

  const bucket = client.storage.from('ledger-statements');
  const { data: file, error } = await bucket.download(path, {}, { cache: 'no-store' });
  if (error || !file) return json({ error: 'Statement unavailable' }, 404);
  // The parser only needs the in-memory copy after this point.
  if ((await bucket.remove([path])).error) return json({ error: 'Could not remove statement draft' }, 503);

  if (!file.size || file.size > 2 * 1024 * 1024) return issue('Choose a PDF statement up to 2 MB.');
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    const pdf = await getDocumentProxy(bytes, {
      useSystemFonts: false, disableFontFace: true, useWorkerFetch: false, maxImageSize: 0,
    });
    try {
      if (pdf.numPages > 15) return issue('Choose a statement with at most 15 pages.');
      const { text } = await extractText(pdf, { mergePages: false });
      if (!text.some((page) => page.trim())) return issue('No selectable text found. Use a text PDF or export a CSV from your bank.');
      const report = parseStatementPages(text);
      if (!report) return issue('This statement has more than 250 candidate rows. Import a smaller statement or use CSV.');
      if (!report.rows.length) return issue('No supported expense rows were found. Try a CSV export from your bank.');
      return json(report);
    } finally {
      await pdf.loadingTask.destroy();
    }
  } catch {
    return issue('Could not read this PDF. Choose a valid, unencrypted statement.');
  }
});
