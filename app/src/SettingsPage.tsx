import { useState } from 'react';
import type { ReactNode } from 'react';
import { changeAppearance, initialTheme, themes } from './appearance';
import { dashboardWidgets, saveDashboardPreferences } from './dashboardPreferences';
import type { DashboardPreferences } from './dashboardPreferences';
import { Icon } from './Icon';

const tools = [
  { route: 'reports', icon: 'reports', label: 'Reports' },
  { route: 'import', icon: 'upload', label: 'Import expenses' },
  { route: 'receipts', icon: 'receipt', label: 'Receipt review' },
  { route: 'export', icon: 'download', label: 'Export data' },
  { route: 'categories', icon: 'categories', label: 'Manage categories' },
] as const;

export function SettingsPage({ dashboard, onDashboardChange, signOut }: {
  dashboard: DashboardPreferences;
  onDashboardChange: (next: DashboardPreferences) => void;
  signOut: ReactNode;
}) {
  const [theme, setTheme] = useState(initialTheme);

  return (
    <div className="settings-layout">
      <section className="panel settings-tools" aria-labelledby="settings-tools">
        <h2 id="settings-tools">Tools</h2>
        <ul className="settings-links">
          {tools.map(({ route, icon, label }) => (
            <li key={route}>
              <a href={'#/' + route}>
                <span className="settings-link-icon"><Icon name={icon} /></span>
                <span>{label}</span>
                <Icon name="forward" />
              </a>
            </li>
          ))}
        </ul>
      </section>
      <div className="settings-preferences">
        <fieldset className="panel appearance">
          <legend>Appearance</legend>
          <div className="theme-options">
            {themes.map((option) => (
              <label key={option}>
                <input type="radio" name="appearance" value={option} checked={theme === option}
                  onChange={() => {
                    changeAppearance(option);
                    setTheme(option);
                  }} />
                {option}
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="panel appearance widget-options">
          <legend>Dashboard widgets</legend>
          {dashboardWidgets.map(({ id, label }) => (
            <label key={id}>
              <input type="checkbox" checked={dashboard[id]} onChange={(event) => {
                const next = { ...dashboard, [id]: event.currentTarget.checked };
                onDashboardChange(next);
                saveDashboardPreferences(next);
              }} />
              {label}
            </label>
          ))}
        </fieldset>
        {signOut}
      </div>
    </div>
  );
}
