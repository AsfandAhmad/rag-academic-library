/* Small original portrait of Ustad Kamil for the chat and the Ask Ustad button. */
export default function UstadFace({ className = '' }) {
  return (
    <svg className={`ustad-face ${className}`} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <circle cx="32" cy="32" r="30.5" fill="#17706c" stroke="#d9a63a" strokeWidth="3" />
      <path d="M14 62c1-10 8-14 18-14s17 4 18 14a30 30 0 0 1-36 0z" fill="#efe4c4" />
      <path d="M22 50l6 12h8l6-12" fill="#8a5a2c" opacity=".55" />
      <path d="M17 33c0 12 6 19 15 19s15-7 15-19V25H17z" fill="#e9b48a" />
      <circle cx="16" cy="35" r="4" fill="#dd9f74" /><circle cx="48" cy="35" r="4" fill="#dd9f74" />
      <path d="M17 38c1 13 7 19 15 19s14-6 15-19c-4 4-8 4-15 3-7 1-11 1-15-3z" fill="#fbf8f0" stroke="#c9bfa8" />
      <path d="M26 45c3 3 9 3 12 0" fill="none" stroke="#7a2a1c" strokeWidth="2" strokeLinecap="round" />
      <path d="M32 36c-1 3-3 4-1 5h2" fill="none" stroke="#b77a50" strokeWidth="1.5" strokeLinecap="round" />
      <g fill="#fff" fillOpacity=".55" stroke="#5b4023" strokeWidth="1.8">
        <circle cx="25" cy="34" r="5.5" /><circle cx="39" cy="34" r="5.5" /><path d="M30.5 33.5q1.5-1.5 3 0" fill="none" />
      </g>
      <path d="M23 35q2-2 4 0M37 35q2-2 4 0" fill="none" stroke="#2b1712" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M12 26C11 12 21 5 33 5s20 8 19 21c-6-4-12-6-20-6s-14 2-20 6z" fill="#fbf8f0" stroke="#c9bfa8" />
      <path d="M13 22C22 12 38 9 47 11M20 21C28 13 42 12 51 20M16 13c8-3 20-2 34 4" fill="none" stroke="#cfc5ad" strokeWidth="1.6" />
    </svg>
  );
}
