/* Original flat artwork shown while 3D loads, when it cannot run, and for reduced motion. */
export function BackgroundFallback({ day }) {
  return (
    <>
      <svg className="mk3d-scene-night" data-shown={!day} viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="mkNightSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#0b1233" /><stop offset=".55" stopColor="#24306b" /><stop offset=".78" stopColor="#4a4f8f" />
          </linearGradient>
          <radialGradient id="mkMoonGlow"><stop offset="0" stopColor="#b9c3f0" stopOpacity=".55" /><stop offset="1" stopColor="#b9c3f0" stopOpacity="0" /></radialGradient>
        </defs>
        <rect width="1600" height="900" fill="url(#mkNightSky)" />
        <g fill="#fff3cf">
          {[[90, 110], [210, 60], [330, 190], [450, 90], [560, 240], [640, 50], [760, 150], [1040, 70], [1130, 210], [1240, 120], [1330, 50], [1420, 180], [1530, 90], [160, 270], [1490, 300], [980, 300]]
            .map(([x, y], i) => <circle key={x} cx={x} cy={y} r={1.4 + (i % 3) * 0.7} />)}
        </g>
        <circle cx="890" cy="230" r="210" fill="url(#mkMoonGlow)" />
        <circle cx="890" cy="230" r="78" fill="#e4e6ee" />
        <g fill="#b9bed0"><circle cx="862" cy="205" r="17" /><circle cx="915" cy="250" r="22" /><circle cx="905" cy="185" r="9" /><circle cx="850" cy="258" r="10" /></g>
        <Desert light="#b98a52" dark="#4c3345" far="#6d5768" sand="#6b4a42" near="#4a3238" />
      </svg>
      <svg className="mk3d-scene-day" data-shown={day} viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="mkDaySky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#3f7fbd" /><stop offset=".45" stopColor="#9cc7df" /><stop offset=".76" stopColor="#f8e0ab" />
          </linearGradient>
          <radialGradient id="mkSunGlow"><stop offset="0" stopColor="#fff6cf" /><stop offset=".3" stopColor="#ffe9a3" stopOpacity=".7" /><stop offset="1" stopColor="#ffe9a3" stopOpacity="0" /></radialGradient>
        </defs>
        <rect width="1600" height="900" fill="url(#mkDaySky)" />
        <g fill="#fff" opacity=".6"><ellipse cx="300" cy="170" rx="210" ry="16" /><ellipse cx="420" cy="195" rx="150" ry="12" /><ellipse cx="1290" cy="140" rx="230" ry="15" /><ellipse cx="1180" cy="330" rx="160" ry="10" /></g>
        <circle cx="890" cy="230" r="270" fill="url(#mkSunGlow)" />
        <circle cx="890" cy="230" r="70" fill="#fffbe0" />
        <Desert light="#e2ae62" dark="#9a6237" far="#dcb37a" sand="#d79a55" near="#bb7c3e" />
      </svg>
    </>
  );
}

function Desert({ light, dark, far, sand, near }) {
  return (
    <>
      <path d="M0 690Q230 610 470 680T960 660T1600 670V900H0Z" fill={far} />
      <path d="M760 690 920 470 1090 690Z" fill={light} /><path d="M920 470 970 690H1090Z" fill={dark} />
      <path d="M1080 720 1330 400 1570 720Z" fill={light} /><path d="M1330 400 1400 720H1570Z" fill={dark} />
      <path d="M130 740 460 300 780 740Z" fill={light} /><path d="M460 300 560 740H780Z" fill={dark} />
      <path d="M0 730Q300 660 640 735T1230 710T1600 735V900H0Z" fill={sand} />
      <path d="M0 820Q270 730 600 815T1180 790T1600 830V900H0Z" fill={near} />
    </>
  );
}

const USTAD_ARMS = {
  idle: <><path d="M76 176Q58 214 92 232L98 214M124 176Q142 214 108 232L102 214" /></>,
  listening: <><path d="M76 176Q52 214 86 226L104 216M124 176Q168 178 158 122" /></>,
  thinking: <><path d="M124 176Q150 222 104 226L78 224M76 176Q54 214 88 170" /></>,
  speaking: <><path d="M76 176Q44 204 34 172M124 176Q156 204 166 172" /></>,
};
const USTAD_HANDS = {
  idle: <path d="M100 194Q90 206 92 226H108Q110 206 100 194Z" />,
  listening: <><circle cx="106" cy="214" r="9" /><ellipse cx="156" cy="112" rx="8" ry="13" /></>,
  thinking: <><circle cx="76" cy="222" r="9" /><circle cx="92" cy="160" r="9" /></>,
  speaking: <><ellipse cx="32" cy="162" rx="8" ry="13" transform="rotate(-18 32 162)" /><ellipse cx="168" cy="162" rx="8" ry="13" transform="rotate(18 168 162)" /></>,
};

export function UstadFallback({ state }) {
  return (
    <svg viewBox="0 0 200 330" preserveAspectRatio="xMidYMid meet" data-ustad={state}>
      <ellipse cx="100" cy="312" rx="72" ry="12" fill="#1f6f6b" stroke="#d9a63a" strokeWidth="3" />
      <g fill="#7a3d22"><path d="M58 308Q56 292 80 292H94V308Z" /><path d="M142 308Q144 292 120 292H106V308Z" /></g>
      <path d="M74 160Q100 146 126 160L146 298Q100 308 54 298Z" fill="#f3e8cc" stroke="#c9b387" strokeWidth="2" />
      <path d="M84 235 78 298M116 235 122 298M100 250V302" stroke="#d8c69c" strokeWidth="2" fill="none" />
      <path d="M76 160 88 152 90 246 64 240Z M124 160 112 152 110 246 136 240Z" fill="#7b4a2a" stroke="#d9a63a" strokeWidth="2" />
      <g fill="none" stroke="#e9dcbb" strokeWidth="19" strokeLinecap="round" strokeLinejoin="round">{USTAD_ARMS[state]}</g>
      <g fill="#e2a87c" stroke="#a96f4a" strokeWidth="1.5">{USTAD_HANDS[state]}</g>
      <g>
        <circle cx="54" cy="104" r="10" fill="#dd9f74" /><circle cx="146" cy="104" r="10" fill="#dd9f74" />
        <circle cx="100" cy="98" r="46" fill="#e8b088" />
        <path d="M55 108Q58 134 74 150L84 166 92 160 100 178 108 160 116 166 126 150Q142 134 145 108Q132 126 100 122Q68 126 55 108Z" fill="#fbfaf5" stroke="#d5d3c8" strokeWidth="1.5" />
        <ellipse cx="100" cy="134" rx={state === 'speaking' ? 11 : 9} ry={state === 'speaking' ? 9 : 4} fill="#7c2f28" />
        <path d="M100 122Q82 116 70 130Q86 134 100 126Q114 134 130 130Q118 116 100 122Z" fill="#fff" stroke="#d5d3c8" />
        <ellipse cx="100" cy="114" rx="9" ry="7" fill="#dc9468" />
        <g fill="#2c1a14"><ellipse cx={state === 'thinking' ? 84 : 81} cy={state === 'thinking' ? 95 : 100} rx="4" ry="5" /><ellipse cx={state === 'thinking' ? 122 : 119} cy={state === 'thinking' ? 95 : 100} rx="4" ry="5" /></g>
        <g fill="#fff" fillOpacity=".18" stroke="#c8922d" strokeWidth="3"><circle cx="81" cy="100" r="14" /><circle cx="119" cy="100" r="14" /><path d="M95 98Q100 94 105 98M67 97 55 94M133 97 145 94" fill="none" /></g>
        <path d="M66 84Q78 74 94 82M134 84Q122 74 106 82" stroke="#fff" strokeWidth="6" strokeLinecap="round" fill="none" />
        <path d="M50 76Q44 26 100 22T150 76Q100 58 50 76Z" fill="#fdfaf0" stroke="#cfc4a6" strokeWidth="2" />
        <path d="M50 74Q92 40 142 46M56 48Q104 38 150 72M74 30Q112 34 148 60" stroke="#cfc4a6" strokeWidth="2.5" fill="none" />
      </g>
      {state === 'thinking' && <g fill="#d9a63a"><circle cx="152" cy="56" r="4" /><circle cx="166" cy="40" r="6" /><circle cx="184" cy="20" r="8" /></g>}
      {state === 'listening' && <path d="M170 96Q178 110 170 126M180 88Q192 110 180 134" stroke="#d9a63a" strokeWidth="4" strokeLinecap="round" fill="none" />}
      {state === 'speaking' && <path d="M160 130Q166 137 160 144M172 122Q182 137 172 152" stroke="#d9a63a" strokeWidth="4" strokeLinecap="round" fill="none" />}
    </svg>
  );
}

export function DragonFallback({ lampOnly }) {
  return (
    <svg viewBox="0 0 300 400" preserveAspectRatio="xMidYMid meet" data-lamp-only={lampOnly}>
      <defs>
        <linearGradient id="mkGold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f8d67c" /><stop offset="1" stopColor="#b8741d" /></linearGradient>
        <linearGradient id="mkBrass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f3cf70" /><stop offset="1" stopColor="#8a5a17" /></linearGradient>
      </defs>
      {!lampOnly && (
        <>
          <g fill="#e9e4da" opacity=".55"><circle cx="228" cy="292" r="20" /><circle cx="248" cy="262" r="26" /><circle cx="214" cy="256" r="18" /><circle cx="262" cy="226" r="16" /></g>
          <g fill="none" strokeLinecap="round" strokeLinejoin="round">
            <path d="M222 318Q258 276 196 258Q92 244 72 204Q62 164 138 158Q226 156 236 122Q238 88 176 82" stroke="#8a4a14" strokeWidth="40" />
            <path d="M222 318Q258 276 196 258Q92 244 72 204Q62 164 138 158Q226 156 236 122Q238 88 176 82" stroke="url(#mkGold)" strokeWidth="34" />
            <path d="M222 318Q258 276 196 258Q92 244 72 204Q62 164 138 158Q226 156 236 122Q238 88 176 82" stroke="#fff0c0" strokeOpacity=".6" strokeWidth="22" strokeDasharray="2 9" strokeLinecap="butt" />
          </g>
          <g fill="#c2321c">
            <path d="M190 62Q226 40 252 52Q236 58 230 70Q256 70 268 88Q242 84 226 92Q246 104 246 120Q222 100 194 100Z" />
            <path d="M52 188 34 176 56 172ZM56 224 36 226 58 208ZM110 146 112 126 128 144ZM168 142 178 124 184 143Z" />
          </g>
          <g fill="none" stroke="#fff0cf" strokeWidth="7" strokeLinecap="round"><path d="M178 54Q194 22 226 14M196 34Q204 24 202 10" /><path d="M160 52Q168 26 190 12" /></g>
          <path d="M206 66Q190 42 158 52L112 68Q90 74 88 86Q92 96 110 92L140 92 104 106Q108 118 130 116Q178 116 200 102Z" fill="url(#mkGold)" stroke="#8a4a14" strokeWidth="3" />
          <path d="M112 94 116 103 121 93ZM128 92 132 101 137 92Z" fill="#fffaf0" />
          <circle cx="156" cy="70" r="7" fill="#fff6d8" /><circle cx="154" cy="70" r="3.5" fill="#5a1408" />
          <path d="M142 62Q158 50 174 62" stroke="#c2321c" strokeWidth="6" fill="none" strokeLinecap="round" />
          <circle cx="98" cy="79" r="3" fill="#5a1408" />
          <path d="M96 90Q62 96 48 128M100 92Q82 116 88 146" stroke="#f8d67c" strokeWidth="3.5" fill="none" strokeLinecap="round" />
        </>
      )}
      <g fill="url(#mkBrass)" stroke="#6e4410" strokeWidth="2.5">
        <path d="M84 338Q40 322 48 352Q56 372 92 364" fill="none" stroke="#c08a2c" strokeWidth="9" />
        <path d="M80 340Q100 326 142 326Q186 326 200 338Q212 330 218 312L232 316Q224 362 178 368Q160 376 142 376Q92 374 80 340Z" />
        <path d="M118 376H166L180 392H104Z" /><path d="M112 328Q142 296 172 328Z" /><circle cx="142" cy="304" r="7" />
      </g>
      <path d="M88 346Q142 362 196 346" stroke="#1f8f8a" strokeWidth="6" fill="none" />
    </svg>
  );
}
