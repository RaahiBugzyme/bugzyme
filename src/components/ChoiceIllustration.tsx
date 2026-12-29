import type { ReactNode } from 'react'

const art: Record<string, ReactNode> = {
  rings: <><circle cx="17" cy="29" r="12"/><circle cx="31" cy="29" r="12"/><path d="m18 9 6-5 6 5-6 7zM24 16v6"/></>,
  glass: <><path d="M13 7h22l-3 16q-8 12-16 0zM24 29v13m-8 1h16M15 17h18"/></>,
  smoke: <><path d="M5 28h34v10H5zM29 28v10M35 21q-8-3-3-9t-1-9M42 22q-5-4 0-9"/></>,
  book: <><path d="M7 12q9-4 17 2v25q-8-6-17-2zM41 12q-9-4-17 2v25q8-6 17-2z"/><path d="M12 19l7 1m-7 6 7 1m10-7 7-1m-7 8 7-1"/></>,
  music: <><path d="M19 33V13l19-4v20M19 19l19-4"/><ellipse cx="13" cy="34" rx="6" ry="5"/><ellipse cx="32" cy="30" rx="6" ry="5"/></>,
  camera: <><path d="M6 16h9l4-6h10l4 6h9v24H6z"/><circle cx="24" cy="27" r="8"/><path d="M35 21h2"/></>,
  plane: <><path d="m7 25 15-5L35 7l5 2-9 15 10 9-3 4-13-7-7 12-4-1 3-15-10 3z"/><path d="M8 9v6m-3-3h6"/></>,
  mountain: <><path d="m4 39 15-28 11 18 5-8 10 18zM14 21l5 4 5-5"/><circle cx="35" cy="10" r="4"/></>,
  cup: <><path d="M9 20h25v10q0 10-12 10T9 30zM34 22h4q9 7-4 11M7 43h30M17 7q-5 5 0 9m10-9q-5 5 0 9"/></>,
  palette: <><path d="M25 6C2 6 1 36 19 40q10 2 7-6t9-7C51 27 43 6 25 6z"/><circle cx="14" cy="20" r="2"/><circle cx="23" cy="13" r="2"/><circle cx="33" cy="16" r="2"/><path d="m28 39 13-15"/></>,
  game: <><path d="M15 16h18q6 0 8 9l3 11q0 8-7 4l-9-7h-8l-9 7q-7 4-7-4l3-11q2-9 8-9zM15 22v10m-5-5h10M31 24h1m5 6h1M20 16V9h8"/></>,
  film: <><rect x="6" y="10" width="36" height="30" rx="3"/><path d="M14 10v30m20-30v30M6 18h8m-8 14h8m20-14h8m-8 14h8"/><path d="m21 19 9 6-9 6z"/></>,
  food: <><path d="M7 25h34q-1 15-17 15T7 25zM12 20q-4-5 0-10m11 10q-4-5 0-10m11 10q-4-5 0-10M11 44h26"/></>,
  plant: <><path d="M24 41V20M24 29C6 29 7 10 7 10q20 0 17 19M24 22C24 8 41 7 41 7s0 19-17 15M15 43h18"/></>,
  heart: <><path d="M24 40 8 25C-5 9 16-1 24 14 32-1 53 9 40 25z"/><path d="m13 25 6-5 7 9 8-9"/></>,
  run: <><circle cx="29" cy="9" r="4"/><path d="m24 17-8 10 12 4-5 12m-3-21 10 2 8-6M16 27l-7 12M10 15h8M5 22h6"/></>,
  cycle: <><circle cx="11" cy="33" r="9"/><circle cx="37" cy="33" r="9"/><path d="m11 33 10-19 9 19H11m10-19h12l4 19M17 10h8m7-3h5"/></>,
  code: <><rect x="5" y="8" width="38" height="28" rx="4"/><path d="m18 17-6 5 6 5m12-10 6 5-6 5m-4-14-4 18M17 42h14m-7-6v6"/></>,
  pen: <><path d="m10 30 23-23 8 8-23 23-12 4zM28 12l8 8M10 30l8 8M25 42h17"/></>,
  dance: <><circle cx="27" cy="8" r="4"/><path d="m24 16-9 8-10-7m19-1 9 10 10-6M24 16l-3 16 10 12m-10-12L7 42"/></>,
  paw: <><path d="M11 34q0-10 13-13 13 3 13 13 0 9-13 4-13 5-13-4z"/><ellipse cx="9" cy="18" rx="4" ry="6"/><ellipse cx="20" cy="11" rx="4" ry="6"/><ellipse cx="31" cy="11" rx="4" ry="6"/><ellipse cx="41" cy="18" rx="4" ry="6"/></>,
  chat: <><path d="M6 9h32v23H21L11 41v-9H6zM14 17h16m-16 7h10"/><path d="M38 17h5v23h-7l-5 4"/></>,
  mic: <><rect x="17" y="5" width="14" height="27" rx="7"/><path d="M10 23q0 17 14 17t14-17M24 40v6M17 46h14M21 13h6m-6 7h6"/></>,
  video: <><rect x="5" y="12" width="26" height="26" rx="5"/><path d="m31 21 12-7v23l-12-7M12 19h6"/></>,
  clock: <><circle cx="24" cy="25" r="17"/><path d="M24 14v12l9 5M18 4h12m-6 0v4M8 7l-4 4m36-4 4 4"/></>,
  moon: <><path d="M34 7C17 7 16 31 35 31 18 53-2 27 13 12q9-8 21-5zM38 5v8m-4-4h8m-4 29v6m-3-3h6"/></>,
  sun: <><circle cx="24" cy="24" r="10"/><path d="M24 3v6m0 30v6M3 24h6m30 0h6M9 9l4 4m22 22 4 4M9 39l4-4m22-22 4-4"/></>,
  compass: <><circle cx="24" cy="24" r="19"/><path d="m16 32 4-12 12-4-4 12zM24 5v4m0 30v4M5 24h4m30 0h4"/></>,
  people: <><circle cx="17" cy="15" r="7"/><circle cx="34" cy="17" r="5"/><path d="M3 42v-6q0-11 14-11t14 11v6M32 28q12 0 12 12M12 35h10"/></>,
  home: <><path d="m4 22 20-17 20 17M10 20v23h28V20M20 43V29h9v14"/><path d="M15 22h3m12 0h3"/></>,
  spark: <><path d="m24 5 5 13 14 6-14 5-5 14-6-14-13-5 13-6zM38 3v8m-4-4h8"/></>,
  bulb: <><path d="M15 32C-2 14 17-2 30 7q18 10 3 25l-3 5H18zM18 42h12m-9 4h6M24 18v18m-6-16 6 5 6-5"/></>,
  briefcase: <><rect x="5" y="15" width="38" height="27" rx="4"/><path d="M16 15V7h16v8M5 25q19 10 38 0M21 26h6v8h-6z"/></>,
  graduate: <><path d="m3 17 21-11 21 11-21 11zM11 22v14q13 10 26 0V22M43 18v20"/></>,
  globe: <><circle cx="24" cy="24" r="19"/><ellipse cx="24" cy="24" rx="9" ry="19"/><path d="M6 18h36M6 30h36"/></>,
  ticket: <><path d="M6 12h36v9q-8 3 0 7v10H6V28q8-4 0-7zM30 12v5m0 5v5m0 5v6M14 18h8m-8 6h6"/></>,
}
const groups: Record<string, string[]> = {
  book: ['books','reading','learning','skills','education'], music: ['music','live_music'], camera: ['photography'],
  plane: ['travel','travel_interests','travel_style','international'], mountain: ['hiking','nature','outdoors','adventure','adventurous'],
  cup: ['coffee','relaxed_conversation'], palette: ['art','museums','creativity','culture'], game: ['gaming','board_games','playful','silly'],
  film: ['movies'], food: ['cooking','food','diet','vegetarian','vegan','omnivore','pescatarian'], plant: ['gardening','growth','sustainability'],
  heart: ['kindness','volunteering','wholesome','thoughtful','dating','long_term','marriage'], run: ['fitness','running','active'], cycle: ['cycling'],
  code: ['technology','coding'], pen: ['writing','honesty'], dance: ['dance'], paw: ['pets','dogs','cats','other_pets','no_pets'],
  chat: ['text','conversation','deeper_talks','communication','friendship_online','outgoing','witty','dry'], mic: ['voice'], video: ['video'],
  clock: ['availability','weekends','weekdays','afternoons','routines','planned'], moon: ['night_owl','evenings','quiet','calm','relaxation'],
  sun: ['early_bird','mornings'], compass: ['exploring','spontaneous','flexible','independent','independence','curious','personality'],
  people: ['friendship','in_person','community','family','family_goals','children','gender','romantic_genders','marital_status'],
  home: ['homebody','lifestyle','cities'], briefcase: ['profession','work','company','education_work'], graduate: ['institute'],
  globe: ['languages'], ticket: ['activities','travel_budget'], spark: ['humor','interests','values'], bulb: ['learning_new_things'],
}
export function illustrationKind(value: string, category = '') {
  if (value === 'marriage') return 'rings'
  if (value === 'long_term') return 'plant'
  if (category === 'smoking') return 'smoke'
  if (category === 'drinking') return 'glass'
  return Object.keys(groups).find(key => groups[key].includes(value)) || Object.keys(groups).find(key => groups[key].includes(category)) || 'spark'
}
export default function ChoiceIllustration({ value, category = '' }: { value: string; category?: string }) {
  const kind = illustrationKind(value, category)
  return <svg className={`choice-art choice-art-${kind}`} viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><circle className="choice-art-wash" cx="26" cy="25" r="18" stroke="none" />{art[kind]}</svg>
}
