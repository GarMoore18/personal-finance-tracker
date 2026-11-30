const paths = {
  home: 'M5 4h5v7H4V5a1 1 0 0 1 1-1Zm9 0h5a1 1 0 0 1 1 1v4h-6Zm-10 11h6v5H5a1 1 0 0 1-1-1Zm10-2h6v6a1 1 0 0 1-1 1h-5Z',
  activity: 'M4 5h16M4 12h16M4 19h16M7 5h.01M7 12h.01M7 19h.01',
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
  back: 'M19 12H5m6-6-6 6 6 6',
  forward: 'M5 12h14m-6-6 6 6-6 6',
  reports: 'M4 4v16h16M9 15v-4m5 4V7m5 8v-5',
  receipt: 'M6 3v18l3-2 3 2 3-2 3 2V3H6Zm3 5h6m-6 4h6',
  categories: 'M3 4h8l9 9a1.5 1.5 0 0 1 0 2l-5 5a1.5 1.5 0 0 1-2 0l-9-9V4Zm5 4h.01',
  edit: 'm14 6 4 4M5 19l4-.75L20 7.5 16.5 4 5.75 15 5 19Z',
};

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
    strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <path d={paths[name]} />
  </svg>;
}
