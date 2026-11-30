const paths = {
  home: 'M3 10.5 12 3l9 7.5M5.5 9.5V20h13V9.5M9.5 20v-6h5v6',
  activity: 'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
  add: 'M12 5v14M5 12h14',
  accounts: 'M3.5 7h15a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7Zm0 0 12-3v3m5 4.5H15a2 2 0 0 0 0 4h5.5M16 13.5h.01',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  upload: 'M12 15V5m-4 4 4-4 4 4M5 15v5h14v-5',
  chevron: 'm6.5 9.5 5.5 5 5.5-5',
  close: 'm6 6 12 12M18 6 6 18',
  calendar: 'M7 3v4m10-4v4M4 9h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z',
  search: 'M16 16l4 4m-2-10a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z',
  filters: 'M4 7h16M4 12h16M4 17h16M8 5v4m8 1v4m-7 1v4',
  download: 'M12 4v10m-4-4 4 4 4-4M5 15v5h14v-5',
};

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
    strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <path d={paths[name]} />
  </svg>;
}
