import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const hostedSuffix = '--thepersonalfinancetracker.netlify.app';
const publicEvidence = process.argv.includes('--netlify-evidence');
const target = new URL(process.env.LEDGER_QA_URL ?? '');
const preview = target.protocol === 'https:' && target.hostname.endsWith(hostedSuffix)
  && /^deploy-preview-\d+$/.test(target.hostname.slice(0, -hostedSuffix.length));
const local = target.protocol === 'http:' && target.hostname === '127.0.0.1';

if ((!preview && !local) || target.username || target.password || (publicEvidence && !preview)) {
  throw new Error('Use a Ledger Netlify deploy preview or a local test server on 127.0.0.1.');
}

const { TEST_EMAIL: email, TEST_PASSWORD: password, CHROME_PATH: chromePath } = process.env;
if (!email || !password) throw new Error('Set TEST_EMAIL and TEST_PASSWORD in the test runner environment.');
const output = publicEvidence ? 'dist/qa' : (process.env.LEDGER_QA_OUTPUT ?? 'qa-captures');
const safePreview = target.origin + '/';
const bundled = chromePath ? null : (await import('@sparticuz/chromium')).default;

const browser = await chromium.launch({
  executablePath: chromePath ?? await bundled.executablePath(),
  args: bundled?.args ?? [],
  headless: true,
});
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await page.goto(safePreview, { waitUntil: 'domcontentloaded' });
  if (new URL(page.url()).origin !== target.origin) throw new Error('Unexpected sign-in origin.');
  await page.getByRole('heading', { name: 'Sign in', exact: true }).waitFor();
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await navigation.waitFor({ timeout: 20_000 });
  console.log('Ledger preview sign-in verified.');

  await mkdir(output, { recursive: true });
  const redaction = publicEvidence ? `
    .activity-day summary > span, .activity-day strong, .activity-day li,
    .activity-matches, .account-info, .account-group h3, .balance-history {
      visibility: hidden !important;
    }
  ` : undefined;
  const capture = (name) => page.screenshot({ path: join(output, name + '.png'), style: redaction });

  await navigation.getByRole('link', { name: 'Activity', exact: true }).click();
  await page.getByRole('region', { name: 'Expense history' }).waitFor();
  await page.getByText('Loading expenses…', { exact: true }).waitFor({ state: 'hidden' });
  await capture('activity');
  await page.getByText(/^Filters(?: \(|$)/).click();
  await capture('activity-filters');

  await navigation.getByRole('link', { name: 'Accounts', exact: true }).click();
  await page.getByRole('heading', { name: 'Accounts', exact: true }).waitFor();
  await page.getByText('Loading accounts…', { exact: true }).waitFor({ state: 'hidden' });
  await capture('accounts');
  console.log('Activity and Accounts screenshots captured.');
} catch {
  throw new Error('Preview QA could not complete. Check preview access and the disposable test account.');
} finally {
  await browser.close();
}
