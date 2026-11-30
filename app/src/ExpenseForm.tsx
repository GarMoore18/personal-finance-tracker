import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { DateControl, SelectControl } from './FieldControl';
import { localToday, normalizeUsdAmount } from './financialInputs';
import type { Transaction } from './transactions';

type Category = { id: string; name: string };

export function ExpenseForm({ client, onSaved, expense, onCancel, onDeleted, allowRepeat = false }: {
  client: SupabaseClient;
  onSaved: () => void;
  expense?: Transaction;
  onCancel?: () => void;
  onDeleted?: () => void;
  allowRepeat?: boolean;
}) {
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [error, setError] = useState('');
  const [invalidField, setInvalidField] = useState('');
  const errorId = useId();
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const submitting = useRef(false);
  const amountInput = useRef<HTMLInputElement>(null);
  const focusAmount = useRef(!!expense);
  const [savedCount, setSavedCount] = useState(0);

  useEffect(() => {
    if (!saving && focusAmount.current) {
      focusAmount.current = false;
      amountInput.current?.focus();
    }
  }, [saving]);

  useEffect(() => {
    const request = new AbortController();
    void (async () => {
      const { data, error } = await client.from('categories')
        .select('id, name').order('sort_order').order('name').abortSignal(request.signal);
      if (request.signal.aborted) return;
      if (error) setLoadFailed(true);
      else setCategories(data);
    })();
    return () => request.abort();
  }, [client, loadAttempt]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const form = event.currentTarget;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const saveAnother = allowRepeat && submitter instanceof HTMLButtonElement && submitter.value === 'another';
    const fields = new FormData(form);
    const enteredAmount = String(fields.get('amount')).trim();
    const amount = normalizeUsdAmount(enteredAmount.startsWith('.') ? '0' + enteredAmount : enteredAmount);
    const description = String(fields.get('description') ?? '').trim();
    const category = String(fields.get('category') ?? '');
    const date = String(fields.get('date') ?? '');
    const notes = String(fields.get('notes') ?? '').trim();
    function reject(field: string, message: string) {
      setInvalidField(field);
      setError(message);
      (form.elements.namedItem(field) as HTMLElement | null)?.focus();
    }
    if (!amount || amount.startsWith('-') || amount === '0.00') {
      reject('amount', 'Enter a positive amount with up to two decimal places.');
      return;
    }
    if (!description) {
      reject('description', 'Enter an expense description.');
      return;
    }
    if (!categories?.some(({ id }) => id === category)) {
      reject('category', 'Choose an expense category.');
      return;
    }
    if (!date) {
      reject('date', 'Choose the expense date.');
      return;
    }

    submitting.current = true;
    setSaving(true);
    setError('');
    setInvalidField('');
    try {
      const transaction = {
        amount, description, category_id: category, occurred_on: date, notes: notes || null,
      };
      const table = client.from('transactions');
      const result = expense
        ? await table.update(transaction).eq('id', expense.id).select('id').maybeSingle()
        : await table.insert(transaction);
      if (result.error || (expense && !result.data)) {
        setError('Could not save the expense. Your entries are still here.');
        return;
      }
    } catch {
      setError('Could not save the expense. Your entries are still here.');
      return;
    } finally {
      submitting.current = false;
      setSaving(false);
    }
    if (saveAnother) {
      form.reset();
      focusAmount.current = true;
      setSavedCount((count) => count + 1);
      return;
    }
    onSaved();
  }

  async function deleteExpense() {
    if (!expense || submitting.current) return;
    submitting.current = true;
    setDeleting(true);
    setError('');
    try {
      const { data, error } = await client.from('transactions')
        .delete().eq('id', expense.id).select('id').maybeSingle();
      if (error || !data) {
        setError('Could not delete the expense. Try again.');
        return;
      }
    } catch {
      setError('Could not delete the expense. Try again.');
      return;
    } finally {
      submitting.current = false;
      setDeleting(false);
    }
    onDeleted?.();
  }

  function errorAttributes(field: string) {
    return invalidField === field ? { 'aria-invalid': true, 'aria-describedby': errorId } : {};
  }

  return (
    <section className="panel expense-panel" aria-label={expense ? 'Edit expense' : 'Expense details'}>
      {allowRepeat && <div className="expense-save-status" role="status">
        {savedCount > 0 && <p className="expense-confirmation">
          {savedCount === 1 ? 'Expense saved.' : `${savedCount} expenses saved.`}
        </p>}
      </div>}
      {loadFailed && (
        <div>
          <p role="alert">Could not load categories.</p>
          <button type="button" className="button-secondary" onClick={() => {
            setLoadFailed(false);
            setLoadAttempt((attempt) => attempt + 1);
          }}>Retry</button>
        </div>
      )}
      {categories?.length === 0 && <p role="status">No expense categories are available. <a href="#/categories">Manage categories</a></p>}
      <form onSubmit={save}>
        <fieldset className="expense-form" disabled={saving || deleting || confirmDelete}>
          <label>Amount (USD)<input ref={amountInput} className="expense-amount" name="amount" inputMode="decimal" placeholder="0.00" defaultValue={expense?.amount} required {...errorAttributes('amount')} /></label>
          <label>Description<input name="description" placeholder="What was it for?" defaultValue={expense?.description} required {...errorAttributes('description')} /></label>
          <div className="expense-context">
            <label>Category
              <SelectControl key={categories === null ? 'loading' : 'loaded'} name="category" defaultValue={expense?.category_id ?? ''} disabled={!categories?.length} required {...errorAttributes('category')}>
                <option value="" disabled>{categories || loadFailed ? 'Choose a category' : 'Loading categories…'}</option>
                {categories?.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
              </SelectControl>
            </label>
            <label>Date<DateControl name="date" type="date" defaultValue={expense?.occurred_on ?? localToday()} required {...errorAttributes('date')} /></label>
          </div>
          <details className="expense-notes" open={!!expense?.notes}>
            <summary>Notes (optional)</summary>
            <textarea name="notes" aria-label="Notes (optional)" rows={2} defaultValue={expense?.notes ?? ''} />
          </details>
          <button className="expense-save" type="submit" disabled={!categories?.length || saving}>
            {saving ? 'Saving…' : expense ? 'Save changes' : 'Save expense'}
          </button>
          {allowRepeat && <button className="button-secondary expense-save-another" type="submit" value="another"
            disabled={!categories?.length || saving}>Save and add another</button>}
          {expense && <div className="expense-edit-actions">
            <button className="button-secondary" type="button" onClick={onCancel}>Cancel</button>
            <button className="button-secondary expense-delete" type="button" onClick={() => {
              setError('');
              setInvalidField('');
              setConfirmDelete(true);
            }}>Delete expense</button>
          </div>}
        </fieldset>
      </form>
      {confirmDelete && <div className="expense-confirm-delete">
        <p>Delete “{expense?.description}”?</p>
        <div className="expense-edit-actions">
          <button className="button-secondary" type="button" disabled={deleting} autoFocus onClick={() => {
            setConfirmDelete(false);
            setError('');
          }}>Keep expense</button>
          <button className="expense-delete-primary" type="button" disabled={deleting} onClick={deleteExpense}>
            {deleting ? 'Deleting…' : 'Confirm deletion'}
          </button>
        </div>
      </div>}
      {error && <p id={errorId} className="notice-error" role="alert">{error}</p>}
    </section>
  );
}
