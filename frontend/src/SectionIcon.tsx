const paths:Record<string,string>={
  dashboard:'M3 3h7v10H3z M14 3h7v6h-7z M3 17h7v4H3z M14 13h7v8h-7z',
  documents:'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h5',
  assistant:'M3 4h18v13H9l-6 4z M8 10h.1 M12 10h.1 M16 10h.1',
  obligations:'M3 5h18v16H3z M7 3v4 M17 3v4 M3 10h18 M9 15l2 2 4-4',
  bills:'M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2z M9 9h6 M9 13h5',
  payments:'M3 8h17l-4-4 M21 16H4l4 4',
  expenses:'M4 4v16h16 M8 8l11 8 M13 16h6v-6',
  budgets:'M10 3a9 9 0 1 0 11 11H10z M14 2v8h8a9 9 0 0 0-8-8z',
  income:'M4 4v16h16 M8 16l11-10 M13 6h6v6',
  subscriptions:'M4 10a8 8 0 0 1 14-3l2 2 M20 4v5h-5 M20 14a8 8 0 0 1-14 3l-2-2 M4 20v-5h5',
  assets:'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10',
  maintenance:'M21 4l-5 5-2-2 5-5a6 6 0 0 0-8 7L3 17a3 3 0 0 0 4 4l8-8a6 6 0 0 0 6-9z',
  'insurance-policies':'M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8 11l3 3 5-5',
  loans:'M2 9l10-6 10 6z M6 12v6 M12 12v6 M18 12v6 M3 21h18',
  reminders:'M12 4a9 9 0 1 0 .01 0 M12 8v5l3 2 M4 2L2 4 M20 2l2 2',
  notifications:'M4 17h16l-2-4v-3a6 6 0 0 0-12 0v3z M10 20q2 3 4 0 M12 2v2',
  categories:'M3 3h9l10 10-9 9L3 12z M8 8h.1',
  'payment-methods':'M2 5h20v14H2z M2 10h20 M6 15h4',
  preferences:'M3 6h6m4 0h8 M9 4h4v4H9z M3 17h10m4 0h4 M13 15h4v4h-4z'
}
export function SectionIcon({name}:{name:string}){
  return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
