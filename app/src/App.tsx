import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { ActivityPage } from './ActivityPage';
import { currentMonth } from './transactions';
import { HomePage } from './HomePage';
import { AccountsPage } from './AccountsPage';
import { ExpenseForm } from './ExpenseForm';
import { Icon } from './Icon';
import { loadDashboardPreferences } from './dashboardPreferences';
import { SettingsPage } from './SettingsPage';

const ReceiptReviewPage = lazy(() => import('./ReceiptReviewPage'));
const ReportsPage = lazy(() => import('./ReportsPage'));
const ExpenseImportPage = lazy(() => import('./ExpenseImportPage'));
const DataExportPage = lazy(() => import('./DataExportPage'));
const CategorySettings = lazy(() => import('./CategorySettings'));

const pages = [
  { id: 'home', label: 'Home', heading: 'Overview' },
  { id: 'activity', label: 'Activity', heading: 'Activity' },
  { id: 'accounts', label: 'Accounts', heading: 'Accounts' },
  { id: 'more', label: 'More', heading: 'Settings' },
] as const;

const routes = [
  ...pages,
  { id: 'add', heading: 'Add expense' },
  { id: 'categories', heading: 'Categories' },
  { id: 'import', heading: 'Import expenses' },
  { id: 'export', heading: 'Export data' },
  { id: 'reports', heading: 'Reports' },
  { id: 'receipts', heading: 'Receipt review' },
] as const;
type Page = (typeof routes)[number];

function currentPage(): Page {
  return routes.find(({ id }) => location.hash === '#/' + id) ?? pages[0];
}

export function App({ signOut, client, owner }: { signOut: ReactNode; client: SupabaseClient; owner: string }) {
  const [page, setPage] = useState(currentPage);
  const [dashboard, setDashboard] = useState(loadDashboardPreferences);
  const [activityMonth, setActivityMonth] = useState(currentMonth);
  const [expenseSavedOn, setExpenseSavedOn] = useState<Page | null>(null);
  const expenseOrigin = useRef<Page>(pages[0]);
  const main = useRef<HTMLElement>(null);
  const previousPage = useRef(page);
  const adding = page.id === 'add';
  const toolPage = !adding && !('label' in page);
  const navigationPage = toolPage ? 'more' : page.id;

  useEffect(() => {
    function navigate() {
      const next = currentPage();
      if (next.id === 'add') {
        if (previousPage.current.id !== 'add') expenseOrigin.current = previousPage.current;
      }
      setExpenseSavedOn((savedOn) => savedOn === next ? savedOn : null);
      setPage(next);
    }
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  useEffect(() => {
    document.title = page.heading + ' | Ledger';
    if (previousPage.current !== page) {
      main.current?.focus();
      window.scrollTo(0, 0);
      previousPage.current = page;
    }
  }, [page]);

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content" onClick={(event) => {
        event.preventDefault();
        main.current?.focus();
      }}>
        Skip to content
      </a>
      <header className="sidebar">
        <a className="brand" href="#/home"><span className="brand-mark" aria-hidden="true" />Ledger</a>
        <div className="app-dock">
          <nav aria-label="Main navigation">
            {pages.map(({ id, label }) => (
              <a key={id} href={'#/' + id}
                aria-current={navigationPage === id ? (page.id === id ? 'page' : 'location') : undefined}>
                <Icon name={id} />
                {label}
              </a>
            ))}
          </nav>
          <a className="expense-action" href={adding ? '#/' + expenseOrigin.current.id : '#/add'}
            aria-label={adding ? 'Cancel expense entry' : 'Add expense'}>
            <Icon name={adding ? 'close' : 'add'} />
            <span>{adding ? 'Cancel' : 'Add expense'}</span>
          </a>
        </div>
      </header>
      <main id="main-content" ref={main} tabIndex={-1}>
        {page.id !== 'home' && page.id !== 'accounts' && <header className="page-heading">
          {toolPage && <a className="page-back" href="#/more"><Icon name="back" /> Back to settings</a>}
          <h1>{page.heading}</h1>
        </header>}
        <div role="status">{expenseSavedOn === page && <p className="expense-confirmation">Expense saved.</p>}</div>
        {page.id === 'home' && <HomePage client={client} widgets={dashboard}
          onCurrentActivity={() => setActivityMonth(currentMonth())} />}
        {page.id === 'activity' && (
          <ActivityPage client={client} month={activityMonth} onMonthChange={setActivityMonth} />
        )}
        {adding && (
          <ExpenseForm client={client} allowRepeat onSaved={() => {
            if (currentPage().id === 'add') {
              setExpenseSavedOn(expenseOrigin.current);
              location.hash = '#/' + expenseOrigin.current.id;
            }
          }} />
        )}
        {page.id === 'accounts' && <AccountsPage client={client} />}
        {toolPage && <Suspense fallback={<p role="status">Loading {page.heading.toLowerCase()}…</p>}>
          {page.id === 'categories' && <CategorySettings client={client} />}
          {page.id === 'import' && <ExpenseImportPage client={client} owner={owner} />}
          {page.id === 'export' && <DataExportPage client={client} />}
          {page.id === 'receipts' && <ReceiptReviewPage client={client} owner={owner} />}
          {page.id === 'reports' && <ReportsPage client={client} />}
        </Suspense>}
        {page.id === 'more' && <SettingsPage dashboard={dashboard} onDashboardChange={setDashboard} signOut={signOut} />}
      </main>
    </div>
  );
}
