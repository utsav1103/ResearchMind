const paths = {
  eye: 'M2 12Q12 -3 22 12Q12 27 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  eyeOff: 'M3 3l18 18 M9 5q7-2 13 7l-3 4 M6 7l-4 5q7 10 15 6 M10 10a3 3 0 0 0 4 4',
  brand: 'M3 5.5c3.5-1 6.5-.4 9 1.5 2.5-1.9 5.5-2.5 9-1.5v13c-3.5-1-6.5-.4-9 1.5-2.5-1.9-5.5-2.5-9-1.5z M12 7v13 M6 10l3 1 M15 11l3-1',
  search: 'M10.5 17a6.5 6.5 0 1 1 0-13 6.5 6.5 0 0 1 0 13z M16 16l4.5 4.5',
  bookmark: 'M6 4h12v16l-6-4-6 4z',
  research: 'M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z',
  folder: 'M3 6h7l2 2h9v12H3z',
  plus: 'M12 5v14 M5 12h14',
  logout: 'M11 5H5v14h6 M9 12h12 M17 8l4 4-4 4',
  upload: 'M4 16v4h16v-4 M12 16V4 M7 9l5-5 5 5',
  download: 'M4 16v4h16v-4 M12 4v12 M7 11l5 5 5-5',
  check: 'M5 12l4 4L19 6',
  document: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6',
  external: 'M13 5h6v6 M19 5l-9 9 M10 5H5v14h14v-5',
} as const;

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}
