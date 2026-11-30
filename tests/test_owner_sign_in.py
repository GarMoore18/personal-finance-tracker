"""Browser regression test for Ledger's sign-in gate with a synthetic Supabase API."""
import base64
from csv import DictReader
from hashlib import sha256
import json
import os
import re
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

from playwright.sync_api import expect, sync_playwright

DIST = Path(__file__).resolve().parents[1] / 'app' / 'dist'
ORIGIN = 'https://ledger-test.supabase.co'
USER = {
    'id': '00000000-0000-4000-8000-000000000001',
    'aud': 'authenticated',
    'email': 'owner@example.test',
    'role': 'authenticated',
    'app_metadata': {},
    'user_metadata': {},
}
PASSWORD = 'local-fixture-password'


def excel_expenses():
    spreadsheet = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    office_rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    package_rel = 'http://schemas.openxmlformats.org/package/2006/relationships'
    names = ['Empty', 'First batch', 'February']
    buffer = BytesIO()
    with ZipFile(buffer, 'w', ZIP_DEFLATED) as workbook:
        sheets = ''.join(f'<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>'
                         for n, name in enumerate(names, 1))
        workbook.writestr('xl/workbook.xml',
            f'<workbook xmlns="{spreadsheet}" xmlns:r="{office_rel}"><sheets>{sheets}</sheets></workbook>')
        relations = ''.join(f'<Relationship Id="rId{n}" Type="{office_rel}/worksheet" Target="worksheets/sheet{n}.xml"/>'
                            for n in range(1, 4))
        relations += f'<Relationship Id="rId4" Type="{office_rel}/styles" Target="styles.xml"/>'
        workbook.writestr('xl/_rels/workbook.xml.rels', f'<Relationships xmlns="{package_rel}">{relations}</Relationships>')
        workbook.writestr('xl/styles.xml', f'<styleSheet xmlns="{spreadsheet}">'
            '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')
        header = ''.join(f'<c r="{column}1" t="inlineStr"><is><t>{label}</t></is></c>'
                         for column, label in zip('ABCDE', ['Date', 'Amount', 'Description', 'Category', 'Notes']))
        for n, description in ((1, ''), (2, 'Unselected expense'), (3, 'Bike lights')):
            data = '' if not description else (
                f'<row r="1">{header}</row><row r="2"><c r="A2" s="1"><v>45350</v></c>'
                '<c r="B2"><v>12.25</v></c>'
                f'<c r="C2" t="inlineStr"><is><t>{description}</t></is></c>'
                '<c r="D2" t="inlineStr"><is><t>Old category</t></is></c></row>')
            workbook.writestr(f'xl/worksheets/sheet{n}.xml',
                f'<worksheet xmlns="{spreadsheet}"><sheetData>{data}</sheetData></worksheet>')
    return buffer.getvalue()


VIEWPORTS = (
    ('compact phone', {'width': 320, 'height': 720}),
    ('phone', {'width': 390, 'height': 844}),
    ('large phone', {'width': 430, 'height': 932}),
    ('desktop', {'width': 1280, 'height': 900}),
)


def encode(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip('=')


def assert_layout(page, *targets):
    width, scroll_width = page.evaluate('() => [window.innerWidth, document.documentElement.scrollWidth]')
    assert scroll_width <= width, f'{page.url} overflows its {width}px viewport ({scroll_width}px document)'
    for target in targets:
        size = target.bounding_box()
        assert size and size['width'] >= 44 and size['height'] >= 44, f'{target} has a small hit area: {size}'


def assert_date_layout(page, field, *, month=False):
    assert_layout(page, field)
    if page.viewport_size['width'] < 768:
        box = field.bounding_box()
        assert box['width'] <= (208 if month else 176), f'{field} fills too much of the mobile layout: {box}'


def test_sign_in(url, browser, viewport):
    page = browser.new_page(viewport=viewport, color_scheme='light')
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    verification_available = False
    token = '.'.join([
        encode({'alg': 'HS256', 'typ': 'JWT'}),
        encode({'sub': USER['id'], 'exp': int(time.time()) + 3600}),
        encode('synthetic signature'),
    ])

    def auth_response(route):
        request = route.request
        path = urlsplit(request.url).path
        headers = {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': '*',
            'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
        }
        status = 200
        body = {}
        if request.method == 'OPTIONS':
            status = 204
        elif path == '/auth/v1/token' and request.post_data_json.get('password') == PASSWORD:
            body = {'access_token': token, 'token_type': 'bearer', 'expires_in': 3600,
                    'refresh_token': 'synthetic-refresh-token', 'user': USER}
        elif path == '/auth/v1/user' and verification_available:
            body = USER
        elif path == '/auth/v1/user':
            status, body = 503, {'message': 'Synthetic verification failure'}
        elif path == '/auth/v1/logout':
            status = 204
        else:
            status, body = 400, {'message': 'Synthetic invalid credentials'}
        if status == 204:
            route.fulfill(status=status, headers=headers)
        else:
            route.fulfill(status=status, headers=headers, json=body)

    page.route(ORIGIN + '/**', auth_response)
    page.goto(url + '#/accounts')
    expect(page.get_by_role('heading', name='Sign in')).to_be_visible()
    expect(page.get_by_role('button', name='Continue with Google')).to_have_count(0)
    assert_layout(page, page.get_by_role('button', name='Sign in'))
    expect(page.get_by_role('navigation')).to_have_count(0)
    page.get_by_label('Email').fill(USER['email'])
    page.get_by_label('Password').fill('wrong-password')
    page.get_by_role('button', name='Sign in').click()
    expect(page.get_by_role('alert')).to_contain_text('Sign-in failed')

    page.get_by_label('Password').fill(PASSWORD)
    page.get_by_role('button', name='Sign in').click()
    expect(page.get_by_role('alert')).to_contain_text('Could not verify your session')
    expect(page.get_by_role('navigation')).to_have_count(0)

    verification_available = True
    page.get_by_role('button', name='Retry').click()
    expect(page.get_by_role('heading', name='Accounts', exact=True)).to_be_visible()
    page.reload()
    expect(page.get_by_role('heading', name='Accounts', exact=True)).to_be_visible()
    page.keyboard.press('Tab')
    expect(page.get_by_role('link', name='Skip to content')).to_be_focused()
    page.keyboard.press('Enter')
    expect(page.get_by_role('main')).to_be_focused()
    page.get_by_role('link', name='More').click()
    page.get_by_role('radio', name='dark').check()
    page.reload()
    expect(page.get_by_role('radio', name='dark')).to_be_checked()
    expect(page.locator('html')).to_have_css('color-scheme', 'dark')
    page.get_by_role('button', name='Sign out').click()
    expect(page.get_by_role('heading', name='Sign in')).to_be_visible()
    page.reload()
    expect(page.get_by_role('heading', name='Sign in')).to_be_visible()
    expect(page.locator('html')).to_have_css('color-scheme', 'dark')
    expect(page.get_by_role('navigation')).to_have_count(0)
    assert not errors, errors
    print('PASS owner sign-in, verification retry, session reload, and sign-out')


def test_account_management(url, browser, viewport):
    """Synthetic REST fixture covers UI behavior, not Supabase RLS."""
    page = browser.new_page(viewport=viewport)
    errors, writes, groups, accounts, snapshots = [], [], [], [], []
    next_id = 1
    page.on('pageerror', lambda error: errors.append(str(error)))
    token = '.'.join([encode({'alg': 'HS256', 'typ': 'JWT'}),
                     encode({'sub': USER['id'], 'exp': int(time.time()) + 3600}),
                     encode('synthetic signature')])

    def api(route):
        nonlocal next_id
        req = route.request
        path = urlsplit(req.url).path
        headers = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*',
                   'Access-Control-Allow-Methods': 'GET, POST, PATCH, OPTIONS',
                   'Content-Type': 'application/json'}
        if req.method == 'OPTIONS':
            route.fulfill(status=204, headers=headers)
        elif path == '/auth/v1/token':
            route.fulfill(status=200, headers=headers, json={
                'access_token': token, 'token_type': 'bearer', 'expires_in': 3600,
                'refresh_token': 'synthetic-refresh-token', 'user': USER})
        elif path == '/auth/v1/user':
            route.fulfill(status=200, headers=headers, json=USER)
        elif path.startswith('/rest/v1/'):
            table = path.rsplit('/', 1)[-1]
            rows = groups if table == 'account_groups' else accounts if table == 'accounts' else snapshots
            if req.method == 'GET':
                if table == 'accounts':
                    rows = [{**row, 'current_balance': float(row['current_balance'])} for row in rows]
                elif table == 'balance_snapshots':
                    rows = [{**row, 'balance': float(row['balance'])}
                            for row in sorted(rows, key=lambda row: row['month'], reverse=True)]
                route.fulfill(status=200, headers=headers, json=rows)
            else:
                payload = req.post_data_json or {}
                writes.append((table, req.method, payload))
                if table == 'accounts' and req.method == 'PATCH':
                    allowed = {'group_id', 'name', 'current_balance', 'balance_observed_on', 'archived_at'}
                    if payload.keys() - allowed:
                        route.fulfill(status=403, headers=headers, json={'message': 'Disallowed account column'})
                        return
                if req.method == 'POST':
                    row = {'id': f'synthetic-{next_id}', 'sort_order': len(groups)} if table == 'account_groups' else {'id': f'synthetic-{next_id}', 'archived_at': None}
                    next_id += 1
                    row.update(payload)
                    rows.append(row)
                    if table == 'accounts':
                        snapshots.append({'account_id': row['id'], 'month': row['balance_observed_on'][:7] + '-01', 'balance': row['current_balance'], 'observed_on': row['balance_observed_on']})
                    route.fulfill(status=201, headers=headers, body='')
                else:
                    row_id = urlsplit(req.url).query.split('id=eq.', 1)[1].split('&', 1)[0]
                    if payload.get('name') == 'Unavailable checking':
                        route.fulfill(headers=headers, json=[])
                        return
                    updated = next(row for row in rows if row['id'] == row_id)
                    if table == 'accounts' and payload.get('balance_observed_on', updated['balance_observed_on']) < updated['balance_observed_on']:
                        route.fulfill(status=409, headers=headers, json={'message': 'A balance observation cannot precede the current observation'})
                    else:
                        updated.update(payload)
                        if table == 'accounts' and 'current_balance' in payload:
                            month = updated['balance_observed_on'][:7] + '-01'
                            snapshot = next((item for item in snapshots if item['account_id'] == row_id and item['month'] == month), None)
                            if snapshot:
                                snapshot.update(balance=updated['current_balance'], observed_on=updated['balance_observed_on'])
                            else:
                                snapshots.append({'account_id': row_id, 'month': month, 'balance': updated['current_balance'], 'observed_on': updated['balance_observed_on']})
                        route.fulfill(headers=headers, json=[{'id': row_id}])
        else:
            route.fulfill(status=204, headers=headers, body='')

    page.route(ORIGIN + '/**', api)
    page.goto(url + '#/accounts')
    page.get_by_label('Email').fill(USER['email'])
    page.get_by_label('Password').fill(PASSWORD)
    page.get_by_role('button', name='Sign in').click()
    expect(page.get_by_role('heading', name='Accounts', exact=True)).to_be_visible()

    page.get_by_role('button', name='Add group').click()
    page.get_by_label('Group name').fill('   ')
    page.get_by_role('button', name='Create group').click()
    expect(page.get_by_role('alert')).to_contain_text('Enter a group name')
    expect(page.get_by_label('Group name')).to_be_focused()
    assert not writes
    page.get_by_label('Group name').fill('Banking')
    page.get_by_role('button', name='Create group').click()
    group = groups[0]
    expect(page.get_by_role('heading', name='Banking')).to_be_visible()
    page.get_by_role('button', name='Add account').click()
    expect(page.get_by_label('Starting balance')).to_have_value('0.00')
    assert_date_layout(page, page.get_by_label('Balance observed on'))
    page.get_by_label('Account name').fill('Everyday checking')
    page.locator('form.account-form select[name="group-id"]').select_option(group['id'])
    page.get_by_label('Starting balance').fill('125.25')
    page.get_by_role('button', name='Create account').click()
    expect(page.get_by_text('Everyday checking')).to_be_visible()
    update = page.get_by_role('button', name='Update balance for Everyday checking')
    history = page.get_by_role('button', name='View monthly history for Everyday checking')
    options = page.get_by_role('button', name='More actions for Everyday checking')
    assert_layout(page, update, history, options)
    assert len({round(button.bounding_box()['y']) for button in (update, history, options)}) == 1
    expect(page.get_by_role('button', name='Edit Everyday checking')).to_have_count(0)

    account = accounts[0]
    today = page.evaluate("""() => { const d = new Date(); return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-'); }""")
    next_month_observed = page.evaluate("""(today) => { const [year, month] = today.split('-').map(Number); const d = new Date(Date.UTC(year, month, 3)); return [d.getUTCFullYear(), String(d.getUTCMonth() + 1).padStart(2, '0'), String(d.getUTCDate()).padStart(2, '0')].join('-'); }""", today)
    assert account['current_balance'] == '125.25' and account['balance_observed_on'] == today
    assert snapshots[0]['balance'] == '125.25' and snapshots[0]['month'].endswith('-01')
    assert all('user_id' not in payload for _, _, payload in writes)

    page.get_by_role('button', name='View monthly history').first.click()
    expect(page.get_by_role('list', name='Monthly balance history for Everyday checking')).to_contain_text('125.25')
    page.get_by_role('button', name='Update balance for Everyday checking').click()
    page.get_by_label('Current balance').fill('126.75')
    assert_date_layout(page, page.get_by_label('Balance observed on'))
    page.get_by_label('Balance observed on').fill(today)
    page.get_by_role('button', name='Save balance').click()
    expect(page.get_by_role('status').filter(has_text='Balance saved')).to_be_visible()
    assert len([item for item in snapshots if item['account_id'] == account['id']]) == 1
    assert snapshots[0]['balance'] == '126.75'

    page.get_by_role('button', name='Update balance for Everyday checking').click()
    page.get_by_label('Current balance').fill('130.25')
    page.get_by_label('Balance observed on').fill(next_month_observed)
    page.get_by_role('button', name='Save balance').click()
    expect(page.get_by_role('list', name='Monthly balance history for Everyday checking')).to_contain_text('130.25')
    assert sorted(item['month'] for item in snapshots if item['account_id'] == account['id']) == sorted([today[:7] + '-01', next_month_observed[:7] + '-01'])
    write_count = len([write for write in writes if write[0] == 'accounts' and write[1] == 'PATCH' and 'current_balance' in write[2]])
    page.get_by_role('button', name='Update balance for Everyday checking').click()
    page.get_by_label('Current balance').fill('131.00')
    page.get_by_label('Balance observed on').fill(today)
    page.get_by_role('button', name='Save balance').click()
    alert = page.get_by_role('alert')
    expect(alert).to_contain_text(f'on or after {next_month_observed}')
    page.emulate_media(color_scheme='dark')
    expect(page.locator('html')).to_have_css('color-scheme', 'dark')
    expect(alert).to_have_css('color', 'rgb(255, 180, 171)')
    page.emulate_media(color_scheme='light')
    expect(page.locator('html')).to_have_css('color-scheme', 'light')
    expect(alert).to_have_css('color', 'rgb(165, 39, 39)')
    assert len([write for write in writes if write[0] == 'accounts' and write[1] == 'PATCH' and 'current_balance' in write[2]]) == write_count
    assert all(item['balance'] in ('126.75', '130.25') for item in snapshots if item['account_id'] == account['id'])

    page.get_by_role('button', name='Add account').click()
    long_account_name = 'EmergencyReserveAccountForUpcomingHouseholdExpenses'
    page.get_by_label('Account name').fill(long_account_name)
    page.get_by_label('Starting balance').fill('999999999999.99')
    page.get_by_role('button', name='Create account').click()
    expect(page.get_by_text(long_account_name, exact=True)).to_be_visible()
    expect(page.get_by_text('$999,999,999,999.99')).to_be_visible()
    assert_layout(page, page.get_by_role('button', name='More actions for ' + long_account_name))
    assert accounts[1]['group_id'] is None

    page.get_by_role('button', name='Rename').click()
    page.locator('input[id^="rename-"]').fill('Daily banking')
    page.get_by_role('button', name='Save group').click()
    expect(page.get_by_role('heading', name='Daily banking')).to_be_visible()
    page.get_by_role('button', name='More actions for Everyday checking').click()
    page.get_by_role('button', name='Edit Everyday checking').click()
    page.get_by_label('Account name').fill('Unavailable checking')
    page.get_by_role('button', name='Save changes').click()
    expect(page.get_by_role('alert')).to_contain_text('Your entries are still here')
    expect(page.get_by_label('Account name')).to_have_value('Unavailable checking')
    assert account['name'] == 'Everyday checking'
    page.get_by_label('Account name').fill('Joint checking')
    page.locator('select[name=group-id]').select_option(label='Ungrouped')
    page.get_by_role('button', name='Save changes').click()
    expect(page.get_by_text('Joint checking')).to_be_visible()
    assert account['group_id'] is None and account['kind'] == 'asset'
    writes_before_archive = len(writes)
    page.get_by_role('button', name='More actions for Joint checking').click()
    page.get_by_role('button', name='Archive Joint checking', exact=True).click()
    confirmation = page.get_by_role('group', name='Confirm archive Joint checking')
    expect(confirmation).to_be_visible()
    assert len(writes) == writes_before_archive
    confirmation.get_by_role('button', name='Cancel').click()
    assert len(writes) == writes_before_archive
    page.get_by_role('button', name='More actions for Joint checking').click()
    page.get_by_role('button', name='Archive Joint checking', exact=True).click()
    page.get_by_role('group', name='Confirm archive Joint checking').get_by_role('button', name='Confirm archive').click()
    expect(page.get_by_role('heading', name='Archived accounts')).to_be_visible()
    page.get_by_role('button', name='Restore').click()
    expect(page.get_by_role('button', name='More actions for Joint checking')).to_be_visible()
    assert all(method != 'DELETE' for _, method, _ in writes)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors, errors
    print('PASS account grouping, exact balance updates, monthly snapshot history, backdate rejection, archive/restore, mobile overflow, and no JavaScript errors')
    page.close()


def test_manual_expense(url, browser, viewport):
    page = browser.new_page(viewport=viewport,
                            timezone_id='America/Los_Angeles')
    token = '.'.join([encode({'alg': 'HS256', 'typ': 'JWT'}),
                     encode({'sub': USER['id'], 'exp': int(time.time()) + 3600}),
                     encode('synthetic signature')])
    category_id = '00000000-0000-4000-8000-000000000002'
    categories = {category_id: {'id': category_id, 'name': 'Groceries', 'color': '#527435',
                                'icon': 'basket', 'sort_order': 10}}
    category_writes = []
    saved, attempts, changes = [], [], []
    february_reads = []
    import_attempts, imported = [], {}
    spending_requests, balance_requests = [], []
    export_offsets = []
    duplicate_offsets = []
    report_offsets, report_balance_reads = [], []
    receipt_uploads, stored_receipts = [], {}
    statement_paths = []
    staged_statements = set()
    receipt_png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aXM0AAAAASUVORK5CYII=')

    category_requests = 0
    overview_ready = False
    bulk_month = False

    def api(route):
        nonlocal category_requests
        request = route.request
        path = urlsplit(request.url).path
        headers = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*',
                   'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS'}
        if request.method == 'OPTIONS':
            route.fulfill(status=204, headers=headers)
        elif path == '/auth/v1/token':
            route.fulfill(headers=headers, json={
                'access_token': token, 'token_type': 'bearer', 'expires_in': 3600,
                'refresh_token': 'synthetic-refresh-token', 'user': USER})
        elif path == '/auth/v1/user':
            route.fulfill(headers=headers, json=USER)
        elif path.startswith('/storage/v1/object/ledger-statements/') and request.method == 'POST':
            key = path.removeprefix('/storage/v1/object/ledger-statements/')
            assert re.fullmatch(USER['id'] + r'/[a-f0-9-]{36}\.pdf', key)
            statement_paths.append(key)
            staged_statements.add(key)
            route.fulfill(headers=headers, json={'Key': f'ledger-statements/{key}', 'Id': key})
        elif path == '/functions/v1/extract-statement':
            key = request.post_data_json['path']
            assert key == statement_paths[-1] and key in staged_statements
            if len(statement_paths) == 1:
                route.fulfill(status=503, headers=headers, json={'message': 'Synthetic function failure'})
            else:
                staged_statements.remove(key)
                route.fulfill(headers=headers, json={'skipped': 1, 'rows': [
                    {'date': '2024-02-28', 'amount': '14.25', 'description': 'RAIL TICKET'},
                    {'date': '2024-02-28', 'amount': '7.25', 'description': 'BANK PAYMENT'},
                ]})
        elif path == '/storage/v1/object/ledger-statements' and request.method == 'DELETE':
            keys = request.post_data_json['prefixes']
            assert keys == [statement_paths[-1]]
            staged_statements.difference_update(keys)
            route.fulfill(headers=headers, json=[{'name': keys[0]}])
        elif path == '/storage/v1/object/list/ledger-receipts':
            assert request.post_data_json['prefix'] == USER['id']
            assert request.post_data_json['limit'] == 13
            route.fulfill(headers=headers, json=[
                {'id': name, 'name': name.rsplit('/', 1)[1], 'created_at': '2024-02-29T13:00:00Z'}
                for name in stored_receipts])
        elif path.startswith('/storage/v1/object/ledger-receipts/'):
            key = path.removeprefix('/storage/v1/object/ledger-receipts/')
            assert re.fullmatch(USER['id'] + r'/[a-f0-9-]{36}\.png', key)
            assert request.headers['authorization'].startswith('Bearer ')
            if request.method == 'POST':
                assert request.headers['x-upsert'] == 'true'
                receipt_uploads.append(key)
                stored_receipts[key] = receipt_png
                if len(receipt_uploads) == 1:
                    route.fulfill(status=503, headers=headers, json={'message': 'Synthetic lost response'})
                else:
                    route.fulfill(headers=headers, json={'Key': f'ledger-receipts/{key}', 'Id': key})
            else:
                assert request.method == 'GET'
                route.fulfill(headers=headers, content_type='image/png', body=stored_receipts[key])
        elif path == '/storage/v1/object/ledger-receipts' and request.method == 'DELETE':
            keys = request.post_data_json['prefixes']
            assert keys == [receipt_uploads[-1]]
            route.fulfill(headers=headers, json=[{'name': keys[0]}])
            del stored_receipts[keys[0]]
        elif path == '/rest/v1/categories':
            if request.method == 'GET':
                category_requests += 1
                if category_requests == 1:
                    route.fulfill(status=400, headers=headers, json={'message': 'Synthetic load failure'})
                else:
                    route.fulfill(headers=headers, json=list(categories.values()))
            elif request.method == 'POST':
                category_writes.append(request.post_data_json)
                if len(category_writes) == 1:
                    route.fulfill(status=400, headers=headers, json={'message': 'Synthetic category save failure'})
                else:
                    categories['custom'] = {'id': 'custom', 'sort_order': 0, **request.post_data_json}
                    route.fulfill(status=201, headers=headers, json=categories['custom'])
            elif request.method == 'PATCH':
                assert parse_qs(urlsplit(request.url).query)['id'] == [f'eq.{category_id}']
                category_writes.append(request.post_data_json)
                categories[category_id].update(request.post_data_json)
                route.fulfill(headers=headers, json=categories[category_id])
        elif path == '/rest/v1/transactions' and request.method == 'GET':
            query = parse_qs(urlsplit(request.url).query)
            if query.get('select') == ['occurred_on,amount,category_id,categories(name)']:
                assert query['occurred_on'] == [f'gte.{report_start}-01', f'lt.{next_month}-01']
                assert query['order'] == ['occurred_on.desc,id.asc']
                offset, limit = int(query['offset'][0]), int(query['limit'][0])
                report_offsets.append(offset)
                if len(report_offsets) == 1:
                    route.fulfill(status=400, headers=headers, json={'message': 'Synthetic report failure'})
                    return
                rows = [{'occurred_on': today, 'amount': 0.05, 'category_id': category_id,
                         'categories': {'name': 'Food at home'}}] * 200
                rows += [{'occurred_on': today, 'amount': 3.25, 'category_id': 'custom', 'categories': {'name': 'Cycling'}},
                         {'occurred_on': previous_month + '-01', 'amount': 1.25, 'category_id': 'custom',
                          'categories': {'name': 'Cycling'}}]
                route.fulfill(headers=headers, json=rows[offset:offset + limit])
                return
            if query.get('select') == ['occurred_on,amount,description']:
                if query['occurred_on'] == ['in.(2024-02-28)']:
                    route.fulfill(headers=headers, json=[])
                    return
                assert query['occurred_on'] == ['in.(2024-02-28,2024-02-29)']
                assert query['order'] == ['occurred_on.desc,id.asc']
                offset, limit = int(query['offset'][0]), int(query['limit'][0])
                duplicate_offsets.append(offset)
                if len(duplicate_offsets) == 1:
                    route.fulfill(status=400, headers=headers, json={'message': 'Synthetic lookup failure'})
                    return
                rows = [{'occurred_on': '2024-02-29', 'amount': 10.05, 'description': f'Other expense {index}'}
                        for index in range(200)]
                rows.append({'occurred_on': '2024-02-29', 'amount': 10.05, 'description': ' BREAD,  FRESH '})
                route.fulfill(headers=headers, json=rows[offset:offset + limit])
                return
            if query.get('select') == ['occurred_on,amount,description,notes,categories(name)']:
                offset = int(query.get('offset', [0])[0])
                limit = int(query.get('limit', [200])[0])
                export_offsets.append(offset)
                data = [{'occurred_on': '2024-02-29', 'amount': 12.30, 'description': '=1+1',
                         'notes': 'With "quotes", and\nnew lines', 'categories': {'name': 'Groceries'}}] * 201
                route.fulfill(headers=headers, json=data[offset:offset + limit])
                return
            dates = query.get('occurred_on', [])
            rows = []
            if overview_ready:
                rows = [
                    *[{**expense, 'id': f'quick-{index}', 'amount': float(expense['amount']),
                       'categories': {'name': categories[expense['category_id']]['name']}}
                      for index, expense in enumerate(saved)],
                    {'id': '4', 'occurred_on': today, 'amount': 10.10,
                     'description': 'Coffee beans', 'categories': {'name': 'Groceries'}},
                    {'id': '5', 'occurred_on': today, 'amount': 0.20,
                     'description': 'Parking', 'categories': {'name': 'Transport'}},
                ]
            if dates == ['gte.2024-02-01', 'lt.2024-03-01']:
                february_reads.append(dates)
                rows = [
                    *[{**expense, 'id': '1', 'amount': float(expense['amount']),
                       'categories': {'name': 'Groceries'}} for expense in saved],
                    {'id': '2', 'occurred_on': '2024-02-29', 'amount': 0.1,
                     'description': 'Parking meter', 'category_id': 'transport', 'categories': {'name': 'Transport'}},
                    {'id': '3', 'occurred_on': '2024-02-28', 'amount': 8,
                     'description': 'Sandwich', 'category_id': 'dining', 'categories': {'name': 'Dining'}},
                ]
            if query.get('select') == ['occurred_on,amount']:
                assert len(dates) == 2
                offset = int(query.get('offset', [0])[0])
                limit = int(query.get('limit', [200])[0])
                spending_requests.append(offset)
                if bulk_month:
                    rows = [{'occurred_on': today, 'amount': 0.05}] * 201
                    rows = rows[offset:offset + limit]
                rows = [{'occurred_on': row['occurred_on'], 'amount': row['amount']} for row in rows]
            route.fulfill(headers=headers, json=rows)
        elif path == '/rest/v1/current_net_worth':
            balance_requests.append(path)
            route.fulfill(headers=headers, json=[{'net_worth': '-25.05'}] if overview_ready else [])
        elif path == '/rest/v1/accounts':
            query = parse_qs(urlsplit(request.url).query)
            if query.get('select') == ['id,name,kind,archived_at']:
                report_balance_reads.append('accounts')
                route.fulfill(headers=headers, json=[
                    {'id': 'bank', 'name': 'Checking', 'kind': 'asset', 'archived_at': None},
                    {'id': 'card', 'name': 'Credit card', 'kind': 'liability', 'archived_at': None},
                    {'id': 'old', 'name': '=Old savings', 'kind': 'asset', 'archived_at': today + 'T00:00:00Z'},
                ])
                return
            if 'account_groups(name)' in query.get('select', [''])[0]:
                route.fulfill(headers=headers, json=[{'name': '=1+1', 'kind': 'liability',
                    'current_balance': '-75.95', 'balance_observed_on': '2024-02-29',
                    'archived_at': '2024-03-01T00:00:00Z', 'account_groups': {'name': 'Banking'}}])
                return
            balance_requests.append(path)
            route.fulfill(headers=headers, json=[{'id': '6', 'name': 'Checking',
                                                  'current_balance': 75.95}] if overview_ready else [])
        elif path == '/rest/v1/balance_snapshots':
            query = parse_qs(urlsplit(request.url).query)
            assert query['select'] == ['account_id,month,balance']
            assert query['order'] == ['account_id.asc,month.asc']
            assert query['month'] == [f'lte.{today[:7]}-01']
            report_balance_reads.append('snapshots')
            route.fulfill(headers=headers, json=[
                {'account_id': 'bank', 'month': baseline + '-01', 'balance': '100.10'},
                {'account_id': 'bank', 'month': today[:7] + '-01', 'balance': '110.10'},
                {'account_id': 'card', 'month': previous_month + '-01', 'balance': '150.10'},
                {'account_id': 'old', 'month': previous_month + '-01', 'balance': '25.00'},
            ])
        elif path == '/rest/v1/transactions' and request.method in ('PATCH', 'DELETE'):
            assert parse_qs(urlsplit(request.url).query)['id'] == ['eq.1']
            changes.append(request.method)
            if request.method == 'PATCH':
                saved[0].update(request.post_data_json)
            else:
                saved.clear()
            route.fulfill(headers=headers, json=[{'id': '1'}])
        elif path == '/rest/v1/transactions' and request.method == 'POST':
            payload = request.post_data_json
            if isinstance(payload, list):
                assert parse_qs(urlsplit(request.url).query)['on_conflict'] == ['id']
                assert 'resolution=ignore-duplicates' in request.headers['prefer']
                import_attempts.append(payload)
                for row in payload:
                    imported.setdefault(row['id'], row)
                if len(import_attempts) == 1:
                    route.fulfill(status=503, headers=headers, json={'message': 'Synthetic lost confirmation'})
                else:
                    route.fulfill(status=201, headers=headers, body='')
                return
            attempts.append(request.post_data_json)
            if len(attempts) == 1:
                route.fulfill(status=400, headers=headers, json={'message': 'Synthetic write failure'})
            else:
                saved.append(request.post_data_json)
                route.fulfill(status=201, headers=headers, body='')
        else:
            route.fulfill(status=404, headers=headers)

    page.route(ORIGIN + '/**', api)
    page.goto(url + '#/home')
    page.get_by_label('Email').fill(USER['email'])
    page.get_by_label('Password').fill(PASSWORD)
    page.get_by_role('button', name='Sign in').click()
    page.get_by_role('link', name='Add expense').click()
    today = page.evaluate("""() => new Intl.DateTimeFormat('en-CA', {
        year: 'numeric', month: '2-digit', day: '2-digit'
    }).format(new Date())""")
    expect(page.get_by_label('Date', exact=True)).to_have_value(today)
    assert_date_layout(page, page.get_by_label('Date', exact=True))
    expect(page.get_by_role('alert')).to_have_text('Could not load categories.')
    expect(page.get_by_role('button', name='Save expense')).to_be_disabled()
    page.get_by_role('button', name='Retry').click()

    page.get_by_label('Description').fill('  Market supplies  ')
    page.get_by_label('Category').select_option(label='Groceries')
    page.get_by_label('Date', exact=True).fill('2024-02-29')
    notes = page.get_by_label('Notes (optional)')
    expect(notes).to_be_hidden()
    page.locator('summary').filter(has_text='Notes (optional)').click()
    notes.fill('  Weekly shop  ')
    save = page.get_by_role('button', name='Save expense')
    assert_layout(page, save, page.get_by_label('Amount (USD)'), page.get_by_label('Category'))
    if viewport['width'] == 320:
        page.get_by_role('main').focus()
        for _ in range(12):
            page.keyboard.press('Tab')
            if save.evaluate('(button) => button === document.activeElement'):
                break
        expect(save).to_be_focused()
        save_box = save.bounding_box()
        nav_box = page.get_by_role('navigation', name='Main navigation').bounding_box()
        assert save_box['y'] + save_box['height'] <= nav_box['y'], 'Bottom navigation covers Save expense'
    page.get_by_label('Amount (USD)').fill('12.345')
    save.click()
    expect(page.get_by_role('alert')).to_contain_text('up to two decimal places')
    expect(page.get_by_label('Amount (USD)')).to_be_focused()
    expect(page.get_by_label('Amount (USD)')).to_have_accessible_description(
        'Enter a positive amount with up to two decimal places.')
    assert not attempts

    page.get_by_label('Amount (USD)').fill('12.3')
    page.get_by_label('Description').fill('   ')
    save.click()
    expect(page.get_by_label('Description')).to_be_focused()
    expect(page.get_by_label('Description')).to_have_accessible_description('Enter an expense description.')
    assert not attempts
    page.get_by_label('Description').fill('  Market supplies  ')
    save.click()
    expect(page.get_by_role('alert')).to_contain_text('Your entries are still here')
    expect(page.get_by_label('Amount (USD)')).to_have_value('12.3')
    expect(page.get_by_label('Notes (optional)')).to_have_value('  Weekly shop  ')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')

    save.click()
    expect(page.get_by_role('heading', name='Overview', exact=True)).to_be_visible()
    expect(page.get_by_role('status').filter(has_text='Expense saved.')).to_be_visible()
    assert saved == [{'amount': '12.30', 'description': 'Market supplies',
                      'category_id': category_id, 'occurred_on': '2024-02-29',
                      'notes': 'Weekly shop'}], saved
    print('PASS manual expense date, category retry, amount validation, failed write recovery, and successful save')

    page.get_by_role('link', name='Activity', exact=True).click()
    expect(page.get_by_role('status').filter(has_text='Expense saved.')).to_have_count(0)
    expect(page.get_by_text('No expenses for this month.')).to_be_visible()
    page.get_by_label('Month', exact=True).fill('2024-02')
    dates = page.locator('.activity-day')
    expect(dates).to_have_count(2)
    latest, earlier = dates.nth(0), dates.nth(1)
    expect(latest.locator('summary')).to_contain_text('$12.40')
    heading = latest.locator('summary')
    total = heading.get_by_text('$12.40')
    heading_box, total_box = heading.bounding_box(), total.bounding_box()
    assert heading_box['x'] + heading_box['width'] - total_box['x'] - total_box['width'] >= 6
    expect(latest.get_by_text('Market supplies')).to_be_visible()
    expect(latest.get_by_text('Groceries')).to_be_visible()
    expect(latest.get_by_text('$12.30', exact=True)).to_be_visible()
    expect(earlier.locator('summary')).to_contain_text('$8.00')
    expect(earlier.get_by_text('Sandwich')).to_be_hidden()
    earlier.locator('summary').click()
    expect(earlier.get_by_text('Sandwich')).to_be_visible()
    latest.locator('summary').click()
    expect(latest.get_by_text('Market supplies')).to_be_hidden()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    print('PASS monthly activity, daily totals, expense details, and expandable groups')

    search = page.get_by_role('searchbox', name='Search descriptions')
    reads_before_filtering = len(february_reads)
    matching = page.get_by_role('status', name='Filtered expense totals')
    expect(matching).to_be_empty()
    expect(page.locator('.activity-month-total')).to_contain_text('$20.40')
    search.fill('  SaNd  ')
    expect(page.get_by_text('Month total', exact=True)).to_have_count(0)
    expect(dates).to_have_count(1)
    expect(page.get_by_text('Sandwich')).to_be_visible()
    expect(page.get_by_text('Market supplies')).to_have_count(0)
    expect(matching).to_contain_text('1 matching expense')
    expect(matching).to_contain_text('$8.00 total')
    search.fill('meter')
    expect(page.get_by_text('Parking meter')).to_be_visible()
    expect(dates.locator('summary')).to_contain_text('$0.10')
    search.fill('Groceries')
    expect(page.get_by_role('status').filter(has_text='No expenses match')).to_be_visible()
    expect(matching).to_be_empty()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_role('button', name='Clear search').click()
    expect(search).to_have_value('')
    expect(search).to_be_focused()
    expect(dates).to_have_count(2)

    page.get_by_text('Filters', exact=True).click()
    filters = page.get_by_role('group', name='Filter expenses in the selected month')
    assert_layout(page, filters.get_by_label('Category'))
    assert_date_layout(page, page.get_by_label('Month', exact=True), month=True)
    for label in ('From date', 'Through date'):
        assert_date_layout(page, filters.get_by_label(label))

    category = filters.get_by_label('Category')
    category.select_option(label='Transport')
    expect(page.get_by_text('Parking meter')).to_be_visible()
    expect(page.get_by_text('Market supplies')).to_have_count(0)
    category.select_option(label='All categories')
    filters.get_by_label('From date').fill('2024-02-29')
    expect(page.get_by_text('Sandwich')).to_have_count(0)
    filters.get_by_role('button', name='Clear dates').click()
    filters.get_by_label('Minimum amount (USD)').fill('8.00')
    expect(page.get_by_text('Sandwich')).to_be_visible()
    expect(page.get_by_text('Parking meter')).to_have_count(0)
    expect(matching).to_contain_text('2 matching expenses')
    expect(matching).to_contain_text('$20.30 total')
    filters.get_by_label('Maximum amount (USD)').fill('7.99')
    expect(filters.get_by_role('alert')).to_contain_text('maximum amount')
    expect(matching).to_be_empty()
    filters.get_by_role('button', name='Clear amounts').click()

    category.select_option(label='Groceries')
    filters.get_by_label('Through date').fill('2024-02-29')
    filters.get_by_label('Maximum amount (USD)').fill('12.30')
    expect(page.get_by_text('Filters (3 active)', exact=True)).to_be_visible()
    expect(page.get_by_text('Market supplies')).to_be_visible()
    expect(matching).to_contain_text('$12.30 total')
    search.fill('meter')
    expect(page.get_by_role('status').filter(has_text='No expenses match your filters')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    filters.get_by_role('button', name='Reset filters').click()
    expect(search).to_have_value('meter')
    expect(page.get_by_text('Parking meter')).to_be_visible()
    expect(matching).to_contain_text('$0.10 total')
    page.get_by_role('button', name='Clear search').click()
    page.get_by_text('Filters', exact=True).click()
    assert len(february_reads) == reads_before_filtering
    print('PASS independent and combined Activity filters, invalid bounds, resets, and mobile overflow')

    earlier.locator('summary').click()
    print('PASS description search, no matches, and keyboard focus after clearing')

    latest.get_by_role('button', name='Edit Market supplies').click()
    editor = page.get_by_role('region', name='Edit expense')
    expect(editor.get_by_label('Description')).to_have_value('Market supplies')
    expect(editor.get_by_label('Amount (USD)')).to_have_value('12.3')
    expect(editor.get_by_label('Amount (USD)')).to_be_focused()
    expect(editor.get_by_label('Category')).to_have_value(category_id)
    expect(editor.get_by_label('Date', exact=True)).to_have_value('2024-02-29')
    assert_date_layout(page, editor.get_by_label('Date', exact=True))
    expect(editor.get_by_label('Notes (optional)')).to_have_value('Weekly shop')
    editor.get_by_label('Description').fill('Discarded edit')
    editor.get_by_role('button', name='Cancel', exact=True).click()
    expect(latest.get_by_role('button', name='Edit Market supplies')).to_be_focused()
    expect(latest.get_by_text('Market supplies')).to_be_visible()
    assert not changes

    latest.get_by_role('button', name='Edit Market supplies').click()
    editor.get_by_label('Description').fill('Market produce')
    editor.get_by_label('Amount (USD)').fill('18.15')
    editor.get_by_role('button', name='Save changes').click()
    expect(latest.get_by_text('Market produce')).to_be_visible()
    expect(latest.locator('summary')).to_contain_text('$18.25')
    expect(earlier.get_by_text('Sandwich')).to_be_visible()
    expect(page.get_by_label('Month', exact=True)).to_have_value('2024-02')

    latest.get_by_role('button', name='Edit Market produce').click()
    editor.get_by_role('button', name='Delete expense').click()
    expect(editor.get_by_text('Delete “Market produce”?')).to_be_visible()
    editor.get_by_role('button', name='Keep expense').click()
    assert changes == ['PATCH']
    editor.get_by_role('button', name='Delete expense').click()
    editor.get_by_role('button', name='Confirm deletion').click()
    expect(latest.get_by_text('Market produce')).to_have_count(0)
    expect(latest.locator('summary')).to_contain_text('$0.10')
    assert changes == ['PATCH', 'DELETE']
    print('PASS expense prefill, cancel, save, confirmed deletion, and preserved Activity context')

    page.get_by_role('link', name='Add expense', exact=True).click()
    expect(page.get_by_role('heading', name='Add expense')).to_be_visible()
    page.get_by_role('link', name='Cancel expense entry').click()
    expect(page.get_by_label('Month', exact=True)).to_have_value('2024-02')
    assert changes == ['PATCH', 'DELETE']

    overview_ready = True
    page.get_by_role('link', name='Home', exact=True).click()
    expect(page.get_by_role('region', name='Spending this month')).to_contain_text('$10.30')
    expect(page.get_by_role('link', name='Reports')).to_have_attribute('href', '#/reports')
    expect(page.get_by_role('img', name='Daily totals', exact=False)).to_have_accessible_name(
        re.compile(r'Peak: \$10\.30 on'))
    expect(page.get_by_role('region', name='Net worth')).to_contain_text('-$25.05')
    expect(page.get_by_role('list', name='Account balances')).to_contain_text('$75.95')
    expect(page.get_by_role('region', name='Recent expenses')).to_contain_text('Coffee beans')
    navigation = page.get_by_role('navigation', name='Main navigation')
    expect(navigation.get_by_role('link', name='Home')).to_have_attribute('aria-current', 'page')
    add_expense = page.get_by_role('link', name='Add expense', exact=True)
    expect(navigation.get_by_role('link')).to_have_count(4)
    expect(navigation.get_by_role('link', name='Add expense')).to_have_count(0)
    expect(add_expense).to_have_count(1)
    assert_layout(page, *navigation.get_by_role('link').all(), add_expense)
    if viewport['width'] < 768:
        heading = page.get_by_role('heading', name='Recent expenses').bounding_box()
        nav = navigation.bounding_box()
        assert heading['y'] + heading['height'] <= nav['y']
        widths = [link.bounding_box()['width'] for link in navigation.get_by_role('link').all()]
        assert max(widths) - min(widths) < 1
        assert add_expense.bounding_box()['x'] >= nav['x'] + nav['width']
    navigation.get_by_role('link', name='More').click()
    page.get_by_role('radio', name='dark').check()
    navigation.get_by_role('link', name='Home').click()
    expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
    expect(page.get_by_role('region', name='Spending this month')).to_contain_text('$10.30')
    expect(page.get_by_role('region', name='Net worth')).to_contain_text('-$25.05')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    print('PASS Home data, navigation targets, and dark theme')

    add_expense.click()
    entry = page.get_by_role('region', name='Expense details')
    amount = entry.get_by_label('Amount (USD)')
    assert amount.evaluate("(field) => parseFloat(getComputedStyle(field).fontSize)") <= 18
    expect(entry.get_by_label('Date', exact=True)).to_have_value(today)
    assert_date_layout(page, entry.get_by_label('Date', exact=True))
    save_another = entry.get_by_role('button', name='Save and add another')
    assert_layout(page, save_another)
    if viewport['width'] == 320:
        expect(save_another).to_be_enabled()
        save_another.focus()
        expect(save_another).to_be_focused()
        save_box = save_another.bounding_box()
        assert save_box['y'] + save_box['height'] <= navigation.bounding_box()['y']
    for description in ('Fresh bread', 'Fresh fruit'):
        amount.fill('.75')
        entry.get_by_label('Description').fill(description)
        entry.get_by_label('Category').select_option(label='Groceries')
        save_another.click()
        expect(amount).to_have_value('')
        expect(amount).to_be_focused()
        expect(entry.get_by_label('Description')).to_have_value('')
        expect(entry.get_by_label('Category')).to_have_value('')
    expect(entry.get_by_role('status').filter(has_text='2 expenses saved.')).to_be_visible()
    page.get_by_role('link', name='Cancel expense entry').click()
    expect(entry).to_have_count(0)
    recent = page.get_by_role('region', name='Recent expenses')
    expect(recent).to_contain_text('Fresh bread')
    expect(recent).to_contain_text('Fresh fruit')
    expect(page.get_by_role('region', name='Spending this month')).to_contain_text('$11.80')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    print('PASS separated navigation and expense action, repeated saves, and refreshed dashboard')

    navigation.get_by_role('link', name='More').click()
    widgets = page.get_by_role('group', name='Dashboard widgets')
    for label in ('Spending this month', 'Recent expenses', 'Net worth'):
        expect(widgets.get_by_role('checkbox', name=label)).to_be_checked()
        widgets.get_by_role('checkbox', name=label).uncheck()
    navigation.get_by_role('link', name='Home').click()
    for label in ('Spending this month', 'Recent expenses', 'Net worth'):
        expect(page.get_by_role('region', name=label)).to_have_count(0)
    expect(add_expense).to_be_visible()
    page.reload()
    page.get_by_role('link', name='Settings', exact=True).click()
    for label in ('Spending this month', 'Recent expenses', 'Net worth'):
        expect(widgets.get_by_role('checkbox', name=label)).not_to_be_checked()
    widgets.get_by_role('checkbox', name='Recent expenses').check()
    navigation.get_by_role('link', name='Home').click()
    expect(page.get_by_role('region', name='Recent expenses')).to_contain_text('Fresh fruit')
    expect(page.get_by_role('region', name='Net worth')).to_have_count(0)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    print('PASS dashboard widget defaults, hiding, persistence, and restoring a widget')

    long_name = 'SubscriptionsAndMemberships' * 4
    categories['long'] = {'id': 'long', 'name': long_name, 'color': '#527435', 'icon': 'repeat', 'sort_order': 20}
    navigation.get_by_role('link', name='More').click()
    page.get_by_role('link', name='Manage categories').click()
    settings = page.get_by_role('region', name='Manage categories')
    groceries_row = settings.get_by_role('listitem').filter(
        has=page.get_by_role('button', name='Edit category Groceries'))
    edit_groceries = groceries_row.get_by_role('button', name='Edit category Groceries')
    expect(groceries_row).to_be_visible()
    assert groceries_row.get_by_text('Groceries', exact=True).evaluate("""(label) => {
        const range = document.createRange();
        range.selectNodeContents(label);
        return range.getClientRects().length === 1;
    }""")
    assert_layout(page, edit_groceries, settings.get_by_role('button', name='Edit category ' + long_name))
    settings.get_by_role('button', name='Add category').click()
    form = settings.get_by_role('form', name='New category')
    assert_layout(page, form.get_by_label('Color'), form.get_by_label('Icon'), form.get_by_role('button', name='Save category'))
    expect(form.get_by_label('Name')).to_be_focused()
    form.get_by_label('Name').fill('  Cycling  ')
    form.get_by_label('Color').fill('#345678')
    form.get_by_label('Icon').select_option('bus')
    form.get_by_role('button', name='Save category').click()
    expect(form.get_by_role('alert')).to_contain_text('Your entries are still here')
    expect(form.get_by_label('Name')).to_have_value('  Cycling  ')
    form.get_by_role('button', name='Save category').click()
    expect(settings.get_by_role('status')).to_have_text('Category created.')
    assert categories['custom']['name'] == 'Cycling'
    assert categories['custom']['color'] == '#345678' and categories['custom']['icon'] == 'bus'
    expect(settings.get_by_role('button', name='Add category')).to_be_focused()

    edit_groceries.click()
    form = settings.get_by_role('form', name='Edit category')
    expect(groceries_row.get_by_role('form', name='Edit category')).to_be_visible()
    expect(edit_groceries).to_have_attribute('aria-expanded', 'true')
    expect(form.get_by_label('Name')).to_be_focused()
    form.get_by_role('button', name='Cancel').click()
    expect(edit_groceries).to_be_focused()
    edit_groceries.click()
    expect(form.get_by_label('Color')).to_have_value('#527435')
    expect(form.get_by_label('Icon')).to_have_value('basket')
    form.get_by_label('Name').fill('Food at home')
    form.get_by_role('button', name='Save category').click()
    expect(settings.get_by_role('status')).to_have_text('Category updated.')
    assert set(category_writes[-1]) == {'name', 'color', 'icon'}
    assert all(expense['category_id'] == category_id for expense in saved)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    navigation.get_by_role('link', name='Home').click()
    expect(page.get_by_role('region', name='Recent expenses')).to_contain_text('Food at home')
    add_expense.click()
    page.get_by_label('Category').select_option(label='Cycling')
    print('PASS category creation, failed save recovery, appearance preferences, and reference-safe rename')
    bulk_month = True
    navigation.get_by_role('link', name='More').click()
    widgets.get_by_role('checkbox', name='Spending this month').check()
    spending_before_bulk = len(spending_requests)
    navigation.get_by_role('link', name='Home').click()
    spending = page.get_by_role('region', name='Spending this month')
    expect(spending).to_contain_text('$10.05')
    expect(spending).to_contain_text('201 expenses')
    assert 200 in spending_requests[spending_before_bulk:]
    print('PASS spending totals across request pages')

    navigation.get_by_role('link', name='More').click()
    page.get_by_role('link', name='Import expenses').click()
    csv = page.get_by_role('region', name='Expense import')
    file_picker = csv.get_by_label('Expense file')
    assert_layout(page, file_picker)
    header = 'Booking date,Cost,Merchant,Group,Notes\r\n'
    valid = '2024-02-29,10.05,"Bread, fresh",Food at home,"First line\nSecond line"\r\n'

    def upload(content):
        file_picker.set_input_files({'name': 'expenses.csv', 'mimeType': 'text/csv', 'buffer': content.encode()})
        expect(csv.get_by_role('group', name='Match columns')).to_be_visible()
        for label, index in [('Date', '0'), ('Amount (USD)', '1'), ('Category', '3')]:
            csv.get_by_role('combobox', name=label, exact=True).select_option(index)

    upload(header + valid + '2025-02-29,2.00,Invalid date,Groceries,\r\n2024-02-29,2.00\r\n'
           '2024-02-28,0.75,train,Food at home,Different category')
    expect(csv.get_by_text('Use a valid date in YYYY-MM-DD format.')).to_be_visible()
    expect(csv.get_by_text('The number of columns differs from the header.')).to_be_visible()
    expect(csv.get_by_role('button', name='Import 4 expenses')).to_be_disabled()
    expect(csv.get_by_role('alert')).to_contain_text('Could not check for possible duplicates.')
    csv.get_by_role('button', name='Retry duplicate check').click()
    expect(csv.get_by_text('Possible duplicate. Same date, amount, and description as a saved expense.')).to_be_visible()
    assert duplicate_offsets == [0, 0, 200]
    csv.get_by_role('checkbox', name='Show only rows with problems').check()
    expect(csv.get_by_text('Bread, fresh')).to_have_count(0)
    assert not import_attempts

    edit_row = csv.get_by_role('button', name='Edit row 3')
    edit_row.click()
    editor = csv.get_by_role('form', name='Edit row 3')
    expect(editor.get_by_label('Date')).to_be_focused()
    assert_date_layout(page, editor.get_by_label('Date'))
    editor.get_by_label('Date').fill('2024-02-28')
    editor.get_by_role('button', name='Cancel').click()
    expect(edit_row).to_be_focused()
    expect(csv.get_by_text('Use a valid date in YYYY-MM-DD format.')).to_be_visible()
    edit_row.click()
    editor.get_by_label('Date').fill('2024-02-28')
    editor.get_by_label('Amount (USD)').fill('.75')
    editor.get_by_label('Description').fill('Train')
    editor.get_by_label('Category').select_option('custom')
    editor.get_by_role('button', name='Apply changes').click()
    expect(edit_row).to_be_focused()
    remove_row = csv.get_by_role('button', name='Remove row 4')
    remove_row.click()
    expect(csv.get_by_role('button', name='Import 3 expenses')).to_be_disabled()
    csv.get_by_role('button', name='Restore removed rows').click()
    expect(csv.get_by_role('button', name='Import 4 expenses')).to_be_disabled()
    remove_row.click()
    expect(csv.get_by_text('Bread, fresh')).to_be_visible()
    expect(csv.get_by_text('Train', exact=True)).to_be_visible()
    csv.get_by_role('checkbox', name='Show only possible duplicates').check()
    expect(csv.get_by_text('Train', exact=True)).to_have_count(0)
    expect(csv.get_by_text('Possible duplicate. Same date, amount, and description as CSV row 3.')).to_be_visible()
    csv.get_by_role('group', name='Possible duplicate on row 2').get_by_role('button', name='Keep').click()
    skip = csv.get_by_role('group', name='Possible duplicate on row 5').get_by_role('button', name='Skip')
    skip.click()
    expect(skip).to_have_attribute('aria-pressed', 'true')
    assert duplicate_offsets == [0, 0, 200]
    assert_layout(page, csv.get_by_role('button', name='Import 2 expenses'))
    assert not import_attempts
    csv.get_by_role('button', name='Import 2 expenses').click()
    expect(csv.get_by_role('alert')).to_contain_text('Could not confirm the import.')
    expect(file_picker).to_be_disabled()
    expect(csv.get_by_text('Bread, fresh')).to_be_visible()
    csv.get_by_role('button', name='Retry import').click()
    expect(csv.get_by_role('status').filter(has_text='Imported 2 expenses.')).to_be_visible()
    assert len(imported) == 2 and import_attempts[0] == import_attempts[1]
    assert duplicate_offsets == [0, 0, 200]
    first, second = import_attempts[0]
    assert first == {'id': first['id'], 'occurred_on': '2024-02-29', 'amount': '10.05',
                     'description': 'Bread, fresh', 'category_id': category_id, 'notes': 'First line\nSecond line'}
    assert second['category_id'] == 'custom' and second['amount'] == '0.75' and second['notes'] is None
    print('PASS CSV mapping, row correction and removal, duplicate check and choices, explicit import, and safe retry')

    file_picker.set_input_files({'name': 'expenses.xls', 'mimeType': 'application/vnd.ms-excel', 'buffer': b'old'})
    expect(csv.get_by_role('alert')).to_have_text('Choose a .csv, .xlsx, or .pdf file.')
    xlsx_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    file_picker.set_input_files({'name': 'invalid.xlsx', 'mimeType': xlsx_type, 'buffer': b'invalid'})
    expect(csv.get_by_role('alert')).to_contain_text('Could not open this Excel workbook.')
    workbook = {'name': 'expenses.XLSX', 'mimeType': xlsx_type, 'buffer': excel_expenses()}
    file_picker.set_input_files(workbook)
    worksheet = csv.get_by_role('combobox', name='Worksheet')
    expect(worksheet).to_have_value('1')
    expect(worksheet.locator('option:disabled').filter(has_text='Empty (needs a header and data)')).to_have_count(1)
    expect(csv.get_by_text('Unselected expense', exact=True)).to_be_visible()
    worksheet.select_option(label='February')
    expect(csv.get_by_text('Unselected expense', exact=True)).to_have_count(0)
    expect(csv.get_by_text('Bike lights', exact=True)).to_be_visible()
    expect(csv.get_by_text('Row 2 · 2024-02-28 · Old category')).to_be_visible()
    confirm_excel = csv.get_by_role('button', name='Import 1 expense')
    expect(confirm_excel).to_be_disabled()
    csv.get_by_role('button', name='Edit row 2').click()
    excel_editor = csv.get_by_role('form', name='Edit row 2')
    excel_editor.get_by_label('Category').select_option('custom')
    excel_editor.get_by_role('button', name='Apply changes').click()
    expect(confirm_excel).to_be_enabled()
    assert_layout(page, confirm_excel)
    assert len(import_attempts) == 2
    confirm_excel.click()
    expect(csv.get_by_role('status').filter(has_text='Imported 1 expense.')).to_be_visible()
    expect(worksheet).to_have_value('-1')
    expect(worksheet.locator('option:disabled').filter(has_text='February (imported)')).to_have_count(1)
    worksheet.select_option(label='First batch')
    expect(csv.get_by_text('Unselected expense', exact=True)).to_be_visible()
    added, = import_attempts[-1]
    assert added == {'id': added['id'], 'occurred_on': '2024-02-28', 'amount': '12.25',
                     'description': 'Bike lights', 'category_id': 'custom', 'notes': None}
    print('PASS Excel worksheet selection, numeric date and amount, correction, confirmation, and unsupported file feedback')

    statement_file = {'name': 'synthetic.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.7 fixture'}
    file_picker.set_input_files(statement_file)
    assert not statement_paths and len(import_attempts) == 3
    pdf_extract = csv.get_by_role('button', name='Extract PDF rows')
    assert_layout(page, pdf_extract)
    pdf_extract.click()
    expect(csv.get_by_role('alert')).to_contain_text('Could not extract this statement.')
    assert len(statement_paths) == 1 and not staged_statements
    pdf_extract.click()
    expect(csv.get_by_text('RAIL TICKET', exact=True)).to_be_visible()
    expect(csv.get_by_text('Ledger could not read 1 possible transaction line.', exact=False)).to_be_visible()
    expect(csv.get_by_role('link', name='Open original PDF')).to_be_visible()
    expect(csv.get_by_role('button', name='Import 2 expenses')).to_be_disabled()
    csv.get_by_label('Default category').select_option('custom')
    csv.get_by_role('button', name='Remove row 2').click()
    csv.get_by_role('button', name='Edit row 1').click()
    pdf_editor = csv.get_by_role('form', name='Edit row 1')
    pdf_editor.get_by_label('Description').fill('Rail fare')
    pdf_editor.get_by_role('button', name='Apply changes').click()
    assert len(import_attempts) == 3 and len(statement_paths) == 2 and not staged_statements
    csv.get_by_role('button', name='Import 1 expense').click()
    expect(csv.get_by_role('status').filter(has_text='Imported 1 expense.')).to_be_visible()
    added, = import_attempts[-1]
    assert added == {'id': added['id'], 'occurred_on': '2024-02-28', 'amount': '14.25',
                     'description': 'Rail fare', 'category_id': 'custom', 'notes': None}
    print('PASS PDF staging cleanup, extraction retry, editable candidates, and explicit confirmation')

    navigation.get_by_role('link', name='More').click()
    tools = page.get_by_role('region', name='Tools')
    export_box = tools.get_by_role('link', name='Export data').bounding_box()
    appearance_box = page.get_by_role('group', name='Appearance').bounding_box()
    assert_layout(page, tools.get_by_role('link', name='Export data'))
    if viewport['width'] < 960:
        assert export_box['y'] < appearance_box['y']
    else:
        assert export_box['x'] < appearance_box['x']
    page.get_by_role('link', name='Export data').click()
    exports = page.get_by_role('region', name='Download Ledger data')
    download_csv = exports.get_by_role('button', name='Download CSV', exact=True)
    expenses_choice = exports.get_by_role('radio', name='Expenses', exact=True)
    csv_choice = exports.get_by_role('radio', name='CSV', exact=True)
    expect(expenses_choice).to_be_checked()
    expect(csv_choice).to_be_checked()
    assert_layout(page, download_csv, expenses_choice.locator('..'), csv_choice.locator('..'))
    assert not export_offsets
    with page.expect_download() as expense_download:
        download_csv.click()
    expense_file = expense_download.value
    assert expense_file.suggested_filename == f'ledger-expenses-{today}.csv'
    rows = list(DictReader(StringIO(Path(expense_file.path()).read_text(encoding='utf-8-sig'))))
    assert export_offsets == [0, 200] and len(rows) == 201
    assert rows[0] == {'date': '2024-02-29', 'amount': '12.30', 'description': "'=1+1",
                       'category': 'Groceries', 'notes': 'With "quotes", and\nnew lines'}

    expenses_choice.press('ArrowDown')
    expect(exports.get_by_role('radio', name='Account balances')).to_be_checked()
    csv_choice.press('ArrowDown')
    expect(exports.get_by_role('radio', name='Excel')).to_be_checked()
    download_excel = exports.get_by_role('button', name='Download Excel', exact=True)
    with page.expect_download() as account_download:
        download_excel.click()
    account_file = account_download.value
    assert account_file.suggested_filename == f'ledger-accounts-{today}.xlsx'
    with ZipFile(account_file.path()) as workbook:
        ns = {'sheet': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        cells = ElementTree.fromstring(workbook.read('xl/worksheets/sheet1.xml'))
        assert cells.find(".//sheet:c[@r='C2']/sheet:v", ns).text == '-75.95'
        assert cells.find('.//sheet:f', ns) is None
        matching_xml = b''.join(workbook.read(path) for path in workbook.namelist() if path.endswith('.xml'))
        assert all(expected in matching_xml for expected in (b'=1+1', b'2024-02-29', b'Banking', b'archived'))
    expect(exports.get_by_role('status')).to_have_text('Download ready.')
    print('PASS CSV export pagination, quoting and formula safety, and Excel balance values')

    def shift_month(offset):
        year, month = map(int, today[:7].split('-'))
        shifted_year, shifted_month = divmod(year * 12 + month - 1 + offset, 12)
        return f'{shifted_year:04d}-{shifted_month + 1:02d}'

    previous_month, report_start, next_month, baseline = (shift_month(offset) for offset in (-1, -11, 1, -13))
    navigation.get_by_role('link', name='More').click()
    page.get_by_role('link', name='Reports', exact=True).click()
    expect(navigation.get_by_role('link', name='More')).to_have_attribute('aria-current', 'location')
    reports = page.get_by_role('region', name='Financial reports')
    expect(reports.get_by_role('alert')).to_contain_text('Could not load the report.')
    reports.get_by_role('button', name='Retry').click()
    category_report = reports.get_by_role('region', name='Spending by category')
    expect(category_report.get_by_text('$13.25', exact=True)).to_be_visible()
    assert_date_layout(page, category_report.get_by_label('Month'), month=True)
    category_rows = category_report.get_by_role('listitem')
    expect(category_rows.nth(0)).to_have_text('Food at home$10.00')
    expect(category_rows.nth(1)).to_have_text('Cycling$3.25')
    category_report.get_by_label('Month').select_option(previous_month)
    expect(category_report.get_by_text('$1.25', exact=True).first).to_be_visible()
    category_report.get_by_label('Month').select_option(report_start)
    expect(category_report.get_by_text('No expenses for this month.')).to_be_visible()
    trend = reports.get_by_role('list', name='Monthly spending in USD')
    expect(trend.get_by_role('listitem')).to_have_count(12)
    expect(trend.get_by_role('listitem').last).to_contain_text('$13.25')
    trend_download = reports.get_by_role('button', name='Download CSV for spending trend')
    assert trend_download.bounding_box()['y'] < trend.bounding_box()['y']
    expect(category_report.get_by_role('button', name='Download CSV for spending by category')).to_have_count(0)
    def assert_aligned_bars(chart):
        tracks = chart.locator('.report-track').evaluate_all(
            '(tracks) => tracks.map(track => [track.getBoundingClientRect().x, track.getBoundingClientRect().width])')
        assert len(tracks) == 12 and all(track == tracks[0] for track in tracks)

    assert_aligned_bars(trend)
    def download_report(name):
        with page.expect_download() as result:
            reports.get_by_role('button', name=f'Download CSV for {name}', exact=True).click()
        download = result.value
        data = Path(download.path()).read_text(encoding='utf-8-sig')
        rows = list(DictReader(StringIO(data)))
        assert all(row['report'] == name and row['currency'] == 'USD' for row in rows)
        return download.suggested_filename, rows

    category_report.get_by_label('Month').select_option(today[:7])
    filename, rows = download_report('spending by category')
    assert filename == f'ledger-spending-by-category-{today[:7]}.csv'
    assert [(row['label'], row['row_type'], row['amount']) for row in rows] == [
        ('Food at home', 'detail', '10.00'), ('Cycling', 'detail', '3.25'), ('Total spending', 'total', '13.25')]
    assert all(row['period'] == today[:7] for row in rows)
    category_report.get_by_label('Month').select_option(previous_month)
    _, rows = download_report('spending by category')
    assert rows[-1]['period'] == previous_month and rows[-1]['amount'] == '1.25'
    category_report.get_by_label('Month').select_option(report_start)
    assert_layout(page, reports.get_by_role('button', name='Download CSV for spending trend'))
    filename, rows = download_report('spending trend')
    assert filename == f'ledger-spending-trend-{report_start}-to-{today[:7]}.csv'
    assert len(rows) == 12 and rows[0]['amount'] == '0.00'
    assert rows[-1]['period'] == today[:7] and rows[-1]['amount'] == '13.25'
    assert report_offsets == [0, 0, 200] and not report_balance_reads
    reports.get_by_role('button', name='Balances').click()
    history = reports.get_by_role('region', name='Account balance history')
    history_rows = history.get_by_role('listitem')
    expect(history_rows.last).to_contain_text('$110.10')
    expect(history_rows.nth(10)).to_contain_text('—')
    worth = reports.get_by_role('list', name='Monthly net worth in USD')
    expect(worth.get_by_role('listitem').first).to_contain_text('$100.10')
    expect(worth.get_by_role('listitem').nth(10)).to_contain_text('-$25.00')
    expect(worth.get_by_role('listitem').last).to_contain_text('-$40.00')
    assert_aligned_bars(worth)
    account_picker = history.get_by_role('combobox', name='Account', exact=True)
    account_picker.select_option('old')
    expect(history_rows.nth(10)).to_contain_text('$25.00')
    assert_layout(page, account_picker)
    _, rows = download_report('account balance history')
    assert len(rows) == 12 and all(row['label'] == "'=Old savings" for row in rows)
    assert rows[-2]['period'] == previous_month and rows[-2]['amount'] == '25.00'
    assert rows[-1]['amount'] == ''
    _, rows = download_report('net worth history')
    assert len(rows) == 12 and rows[-2]['amount'] == '-25.00' and rows[-1]['amount'] == '-40.00'

    reports.get_by_role('button', name='Spending').click()
    expect(category_report.get_by_text('No expenses for this month.')).to_be_visible()
    reports.get_by_role('button', name='Balances').click()
    expect(account_picker).to_have_value('old')
    expect(worth.get_by_role('listitem').last).to_contain_text('-$40.00')
    assert report_offsets == [0, 0, 200] and sorted(report_balance_reads) == ['accounts', 'snapshots']
    print('PASS report charts and CSV totals, selected periods, missing balances, and read reuse')

    before_receipt = len(attempts)
    page.get_by_role('link', name='Back to settings').click()
    expect(page.get_by_role('heading', name='Settings', exact=True)).to_be_visible()
    page.get_by_role('link', name='Receipt review').click()
    receipt = page.get_by_role('region', name='Receipt image')
    image_file = receipt.get_by_label('Receipt image', exact=True)
    assert_layout(page, image_file)
    image_file.set_input_files({'name': 'wrong.svg', 'mimeType': 'image/svg+xml', 'buffer': b'<svg/>'})
    expect(receipt.get_by_role('alert')).to_contain_text('Choose a JPEG, PNG, or WebP image')
    image_file.set_input_files({'name': 'synthetic.png', 'mimeType': 'image/png', 'buffer': receipt_png})
    private_save = receipt.get_by_role('button', name='Save private copy')
    expect(private_save).to_be_enabled()
    assert_layout(page, private_save)
    assert not receipt_uploads and len(attempts) == before_receipt
    private_save.click()
    expect(receipt.get_by_role('alert')).to_contain_text('Could not save the private copy.')
    private_save.click()
    expect(receipt.get_by_role('status')).to_have_text('Image saved to your private receipts.')
    assert len(receipt_uploads) == 2 and receipt_uploads[0] == receipt_uploads[1]
    assert len(stored_receipts) == 1 and len(attempts) == before_receipt

    page.get_by_role('button', name='Start expense').click()
    expect(page.get_by_role('heading', name='Enter expense details')).to_be_focused()
    details = page.get_by_role('region', name='Expense details')
    details.get_by_label('Amount (USD)').fill('18.25')
    details.get_by_label('Description').fill('Synthetic receipt expense')
    assert_date_layout(page, details.get_by_label('Date', exact=True))
    if viewport['width'] == 1280:
        receipt_category = details.get_by_label('Category')
        receipt_date = details.get_by_label('Date', exact=True)
        for width in (960, 1024):
            page.set_viewport_size({'width': width, 'height': viewport['height']})
            assert_layout(page, receipt_category, receipt_date)
            category_box, date_box = receipt_category.bounding_box(), receipt_date.bounding_box()
            assert date_box['y'] >= category_box['y'] + category_box['height']
            assert min(category_box['width'], date_box['width']) >= 192
        page.set_viewport_size(viewport)
    details.get_by_label('Category').select_option('custom')
    assert len(attempts) == before_receipt
    details.get_by_role('button', name='Save expense').click()
    expect(page.get_by_role('region', name='Enter expense details').get_by_role('status')).to_contain_text('Expense saved.')
    assert len(attempts) == before_receipt + 1 and attempts[-1]['amount'] == '18.25'

    navigation.get_by_role('link', name='More').click()
    page.get_by_role('link', name='Receipt review').click()
    receipt.get_by_role('button', name='Show saved receipts').click()
    receipt.get_by_role('button', name=re.compile('Open receipt ·')).click()
    expect(receipt.get_by_role('img', name='Receipt for manual review')).to_be_visible()
    expect(receipt.get_by_role('link', name='Open full image')).to_be_visible()
    receipt.get_by_role('button', name='Delete saved image').click()
    receipt.get_by_role('button', name='Keep image').click()
    assert len(stored_receipts) == 1
    receipt.get_by_role('button', name='Delete saved image').click()
    receipt.get_by_role('button', name='Delete image', exact=True).click()
    expect(receipt.get_by_role('status')).to_have_text('Receipt image deleted.')
    assert not stored_receipts and len(attempts) == before_receipt + 1
    print('PASS private receipt preview, save retry, manual expense, and receipt retrieval and deletion')
    page.close()


def test_google_sign_in(url, browser, viewport):
    page = browser.new_page(viewport=viewport)
    mode = 'cancel'
    user = USER
    challenge = ''
    exchanges = []
    financial_reads = []
    verification_available = True

    def oauth_api(route):
        nonlocal challenge, user
        request = route.request
        parsed = urlsplit(request.url)
        query = parse_qs(parsed.query)
        headers = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*',
                   'Access-Control-Allow-Methods': 'GET, POST, OPTIONS'}
        if request.method == 'OPTIONS':
            route.fulfill(status=204, headers=headers)
        elif parsed.path == '/auth/v1/authorize':
            assert query['provider'] == ['google'] and query['redirect_to'] == [url]
            assert query['code_challenge_method'] == ['s256']
            challenge = query['code_challenge'][0]
            callback = {'cancel': '#error=access_denied', 'provider-error': '?error=server_error&error_description=private-detail'}
            route.fulfill(status=302, headers={'Location': url + callback.get(mode, '?code=' + mode)})
        elif parsed.path == '/auth/v1/token':
            if query['grant_type'] == ['pkce']:
                body = request.post_data_json
                exchanges.append(body['auth_code'])
                verifier_digest = sha256(body['code_verifier'].encode()).digest()
                assert base64.urlsafe_b64encode(verifier_digest).decode().rstrip('=') == challenge
                if mode == 'expired':
                    route.fulfill(status=400, headers=headers, json={'message': 'Synthetic expired code'})
                    return
                user = {**USER, 'id': '00000000-0000-4000-8000-000000000002'} if mode == 'other' else USER
            else:
                assert query['grant_type'] == ['password'] and request.post_data_json['password'] == PASSWORD
                user = USER
            token = '.'.join([encode({'alg': 'HS256', 'typ': 'JWT'}),
                              encode({'sub': user['id'], 'exp': int(time.time()) + 3600}),
                              encode('synthetic signature')])
            route.fulfill(headers=headers, json={'access_token': token, 'token_type': 'bearer',
                          'expires_in': 3600, 'refresh_token': 'synthetic-refresh-token', 'user': user})
        elif parsed.path == '/auth/v1/user':
            if verification_available:
                route.fulfill(headers=headers, json=user)
            else:
                route.fulfill(status=503, headers=headers, json={'message': 'Synthetic verification failure'})
        elif parsed.path == '/auth/v1/logout':
            route.fulfill(status=204, headers=headers)
        elif parsed.path.startswith('/rest/v1/'):
            financial_reads.append(parsed.path)
            route.fulfill(headers=headers, json=[])
        else:
            route.fulfill(status=404, headers=headers)

    page.route(ORIGIN + '/**', oauth_api)
    page.add_init_script("""if (new URL(location.href).searchParams.get('code') === 'missing-verifier') {
        Object.keys(localStorage).filter(key => key.endsWith('-code-verifier')).forEach(key => localStorage.removeItem(key));
    }""")
    google = page.get_by_role('button', name='Continue with Google', exact=True)
    alert = page.get_by_role('alert')
    navigation = page.get_by_role('navigation')

    page.goto(url + '?code=unrequested')
    expect(alert).to_contain_text('Could not finish Google sign-in')
    assert not exchanges
    expect(page).to_have_url(url)

    page.goto(url + '#/activity')
    assert_layout(page, google, page.get_by_role('button', name='Sign in'))
    for mode, message in (
        ('cancel', 'Google sign-in was cancelled'),
        ('provider-error', 'Could not finish Google sign-in'),
        ('missing-verifier', 'Could not finish Google sign-in'),
        ('expired', 'Could not finish Google sign-in'),
        ('other', 'This account does not have access to Ledger'),
    ):
        google.click()
        expect(alert).to_contain_text(message)
        expect(page).to_have_url(url + '#/activity')
        expect(navigation).to_have_count(0)
        assert not financial_reads
    assert exchanges == ['expired', 'other']
    page.get_by_role('button', name='Sign out').click()
    expect(google).to_be_visible()

    mode = 'owner'
    verification_available = False
    google.click()
    expect(alert).to_contain_text('Could not verify your session')
    expect(navigation).to_have_count(0)
    assert not financial_reads
    verification_available = True
    page.get_by_role('button', name='Retry').click()
    expect(page.get_by_role('heading', name='Activity', exact=True)).to_be_visible()
    assert exchanges == ['expired', 'other', 'owner']
    navigation.get_by_role('link', name='More').click()
    page.get_by_role('button', name='Sign out').click()
    expect(google).to_be_visible()

    page.goto(url + '?code=owner')
    expect(alert).to_contain_text('Could not finish Google sign-in')
    assert exchanges == ['expired', 'other', 'owner']
    page.get_by_label('Email').fill(USER['email'])
    page.get_by_label('Password').fill(PASSWORD)
    page.get_by_role('button', name='Sign in').click()
    expect(page.get_by_role('heading', name='Overview')).to_be_visible()
    page.close()
    print('PASS Google PKCE callbacks, cancellation, denied owner, replay prevention, and password fallback')


def verify_google_build(browser):
    with TemporaryDirectory(prefix='ledger-google-') as output:
        run(['npm', 'run', 'build', '--prefix', str(DIST.parent), '--', '--outDir', output], check=True, env={
            **os.environ, 'LEDGER_SUPABASE_URL': ORIGIN, 'LEDGER_SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_ci_placeholder',
            'LEDGER_GOOGLE_OWNER_ID': USER['id'],
        })
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=output)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                for _, viewport in VIEWPORTS:
                    test_google_sign_in(f'http://127.0.0.1:{server.server_port}/', browser, viewport)
            finally:
                server.shutdown()


if __name__ == '__main__':
    assert (DIST / 'index.html').is_file(), 'Build app/dist with the documented synthetic configuration.'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=DIST)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        chrome = {'executable_path': os.environ['CHROME_PATH']} if os.environ.get('CHROME_PATH') else {}
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(**chrome)
            url = f'http://127.0.0.1:{server.server_port}/'
            for name, viewport in VIEWPORTS:
                print(f'Testing {name} at {viewport["width"]} × {viewport["height"]}', flush=True)
                test_sign_in(url, browser, viewport)
                test_account_management(url, browser, viewport)
                test_manual_expense(url, browser, viewport)
            verify_google_build(browser)
            browser.close()
        server.shutdown()
