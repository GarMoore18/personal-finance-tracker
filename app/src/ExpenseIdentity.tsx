import type { Transaction } from './transactions';

export function ExpenseIdentity({ expense }: { expense: Transaction }) {
  const category = expense.categories?.name ?? 'Uncategorized';
  return (
    <div className="expense-identity">
      <span className="expense-category-mark" aria-hidden="true">{Array.from(category)[0]}</span>
      <div>
        <strong>{expense.description}</strong>
        <small>{category}</small>
      </div>
    </div>
  );
}
