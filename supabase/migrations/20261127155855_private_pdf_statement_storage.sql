insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('ledger-statements', 'ledger-statements', false, 2097152, array['application/pdf']);

create policy "Ledger owners manage their own statement PDFs"
on storage.objects for all to authenticated
using (
  bucket_id = 'ledger-statements'
  and (storage.foldername(name))[1] = (select auth.uid())::text
)
with check (
  bucket_id = 'ledger-statements'
  and storage.foldername(name) = array[(select auth.uid())::text]
  and storage.filename(name) ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$'
);
