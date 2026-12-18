# Demo video script — bruno-ai (Ateliers Michel copilote)

**Length:** no fixed target anymore — ~4:03 of actual VO speech across 19 clips; let each
scene run exactly as long as its content needs and cut, don't stretch scenes or add
padding/filler visuals just to reach a round number like 8:00. If the honest result lands
at 5 minutes, it's 5 minutes. ·
**Language:** English VO, French product terms on screen where relevant ·
**Tone:** fun, energetic, conversational — not a corporate pitch deck read aloud · **Audio:**
**Generated and locked** — ElevenLabs, voice `g14YnDYCsy3k7XLlcKlO`, model
`eleven_multilingual_v2`. 19 clips, one per scene row below, in
`docs/video-assets/audio/` (gitignored, not committed — binary production asset, not
source). Each filename starts with its scene number so sort order matches the script.
**Visuals:** fully generated/illustrated —
**no screen recordings of the live website or the AR prototype**. Every screen, stat and
moment is depicted as an illustration or motion graphic, not a literal capture. Local
image-gen (Krea/ComfyUI) + HyperFrames handle production. Every fact spoken or shown
(numbers, feature behavior, what works/doesn't) still has to be true — illustrated ≠
fabricated. If a visual implies a feature that doesn't exist yet (e.g. iPhone AR
placement), that's exactly as dishonest illustrated as it would be screen-recorded, so the
honesty checklist at the bottom still applies in full.

Columns: **Time** (target timestamp) · **Visual** (illustrated scene/motion graphic to
generate) · **VO** (ElevenLabs script, read it exactly as written — it's written to sound
spoken, not written-then-read) · **Note** (direction for whoever's building the shot).

**Visual style guide (apply consistently across every scene):**
- Flat, warm vector-illustration style — not photoreal, not corporate-stock.
- Recurring character: "Bruno," a simple, friendly line-illustrated carpenter — same
  design every time he appears, for continuity.
- Color palette nods to the real site's actual light theme (warm neutrals, a single accent
  color) rather than inventing an unrelated palette.
- App "screens" are depicted as stylized mockup frames (a simplified browser/phone frame
  with bold iconography and short illustrated text labels) — close enough to communicate
  the real feature, never a pixel-accurate fake screenshot pretending to be a capture.
- Stats are kinetic typography / animated number count-ups, not illustrated screens.

---

## Locked audio clips (generated, real durations — use these for final timing, not the rough Time column)

| File | Duration | Scene |
|---|---|---|
| `00_0000_meet-bruno.mp3` | 9.0s | Meet Bruno |
| `01_0015_the-chaos.mp3` | 16.1s | The chaos |
| `02_0045_the-copilot.mp3` | 10.9s | The copilot |
| `03_0110_client-form.mp3` | 13.4s | Client form |
| `04_0140_field-visit.mp3` | 13.4s | Field visit |
| `05_0220_stats.mp3` | 16.7s | Dashboard stats |
| `06_0250_quote-vat.mp3` | 22.2s | Quote + VAT rule |
| `07_0340_honesty-graph.mp3` | 12.9s | Confidence badges |
| `08_0410_client-view.mp3` | 11.2s | Client-facing view |
| `09_0440_assistant.mp3` | 21.7s | AI assistant |
| `10_0510_live-deployed.mp3` | 11.8s | Live/deployed proof |
| `11_0540_recap.mp3` | 11.0s | Fast recap |
| `12_0610_transition.mp3` | 7.9s | "We didn't stop there" |
| `13_0630_ar-categories.mp3` | 13.3s | AR category picker |
| `14_0650_ar-3d-model.mp3` | 8.7s | 3D model rotate |
| `15_0720_ar-pricing.mp3` | 14.8s | Live pricing badge |
| `16_0740_qr-replay.mp3` | 10.6s | QR replay |
| `17_0755_honesty-ar.mp3` | 11.0s | Honest AR limitation |
| `18_0805_outro.mp3` | 6.0s | Outro |

**Total VO speech: ~242.8s (~4:03).** No fixed total length target — each scene gets only
as much extra visual time beyond its spoken clip as that specific visual actually needs to
read clearly (a quick illustration might need almost none; the graph animation at 06/07
or the AR pricing badge at 15 might need a few real seconds to land). Don't add blank
pauses, slow-motion holds, or extra beats anywhere just to inflate the runtime — if a
scene is ready the moment the audio ends, cut immediately.

---

## Part 1 — bruno-ai

*(The Time column below is planning-stage sequencing, not a literal final cut point —
real timing comes from the locked audio clips above, played back to back with only as
much extra visual time as each scene needs.)*

| Time | Visual | VO | Note |
|---|---|---|---|
| 0:00–0:15 | Title card: "Meet Bruno." Illustrated Bruno character, simple line art, standing next to a window frame, on a plain background. | "Meet Bruno. He fits windows and doors for a living. He is *really* good at it. He is not — and will tell you this himself — a spreadsheet person." | Keep this under 15s. Don't linger. |
| 0:15–0:45 | Illustrated montage: a messy stack of illustrated spreadsheet rows, a crooked illustrated invoice photo, a scribbled illustrated sticky note — all drawn/animated, not real scans. | "Here's what Bruno's business actually runs on: a quote tracker filled in ten different ways, invoices photographed sideways, job-site notes on whatever paper was nearby. It works. Barely. And every time a client calls asking 'where's my quote,' somebody has to go digging." | This is the "problem" beat — keep it light, not grim. The joke is the chaos, not Bruno's competence. |
| 0:45–1:10 | Illustrated "homepage" mockup frame: a simple hero illustration, three stylized service icons, three numbered step icons — styled like the real landing page's content, not copied pixel-for-pixel. | "So we built Bruno a copilot. One site that takes him from 'a client just found us online' all the way to 'the invoice is paid' — and explains *every single number* it shows, instead of just asserting it." | "Explains every number" is the actual differentiator — don't undersell it, it's the real technical core (the knowledge graph). |
| 1:10–1:40 | Illustrated mockup of a simple form (name/city/description fields) with an animated cursor typing, then a checkmark/confetti micro-animation on submit. | "It starts with the client. No account, no app download — just a form. Name, city, what you need done. Hit send, and it's already in Bruno's pipeline." | Keep the form fields generic/illustrated, not literal field labels copied from the real UI. |
| 1:40–2:20 | Illustrated Bruno on a job site (phone in hand), a stylized mockup of a short note-taking form with a tape-measure icon. | "Next, Bruno — or whoever's actually on the job site — logs the visit right from their phone. Notes, measurements, whatever they saw. No more 'I'll write it down when I get back to the office' — which, let's be honest, never happens." | Keep the delivery wry here, not preachy. |
| 2:20–2:50 | Kinetic typography: numbers animate/count up on screen — "12 clients," "99 quotes," "85 invoices," "€408K invoiced." | "And this is Bruno's actual view of his own business. Twelve clients. Ninety-nine quotes. Eighty-five invoices. Four hundred and eight thousand euros invoiced, total. Real numbers, computed live from his real — well, realistically messy — data." | These are real figures pulled from the live system — re-verify them before locking the final cut, even though no screen capture is used. |
| 2:50–3:40 | Illustrated mockup of a single quote "card" — amount, a status pill, a VAT percentage with a small animated magnifying-glass/arrow pointing at it. | "Every quote lives here, with its real status — sent, signed, lost, needs a follow-up. This one, from Monsieur Rouxel, is the biggest quote in the whole system. And see this VAT rate? It's not just a number Bruno has to trust — click it, and it tells you *exactly* which rule produced it, and why." | This is the knowledge-graph moment — the actual "wow" of the core project. Don't rush it. |
| 3:40–4:10 | Illustrated node-and-line graph animation: a quote node connecting to a "rule" node and a "product" node, with two small badges appearing — one green ("certain"), one orange ("à vérifier"). | "And it's honest about what it's sure of. Green means certain, sourced straight from a real document. Orange means 'probably, but a human should double check this one.' It never just guesses and hopes you don't ask." | This "it admits uncertainty" beat is genuinely rare in hackathon demos — worth the extra few seconds. The graph visual can be a simple animated diagram, it's the clearest way to show this without a real screenshot. |
| 4:10–4:40 | Illustrated phone mockup: a simple "client view" card with a plain-language explanation and a big "Accepter" button, a tap animation on the button. | "And the client gets their own version of that same honesty — no dashboard, no login, just their quote, explained in plain language, with a button to accept it when they're ready." | Keep this visually distinct from the admin-side quote card (simpler, friendlier) to communicate it's a different, client-facing view. |
| 4:40–5:10 | Illustrated chat-bubble mockup: a typed question appears ("Which client pays the most?"), then an answer bubble with a name and amount, plus a small orange "unverified" tag. | "And if Bruno just wants an answer instead of hunting for it — he can ask. 'Which client pays the most?' Madame et Monsieur Gaudin, apparently. Six thousand, three hundred fifty-four euros, flagged as unverified because that number came from a looser match in the data — again: honest, not just confident." | This demonstrates both the AI assistant AND the honesty theme landing twice — good callback. |
| 5:10–5:40 | Two simple illustrated logo/platform marks (nothing trademarked or copied — generic "cloud" icons labeled plainly) with an animated line connecting them and a small "live" pulse indicator. | "And none of this is a local demo you have to take our word for. It's actually live — the front end and the backend are both actually deployed, with real persistent storage. Anyone can open these links right now." | Keep this abstract/iconographic rather than recreating real platform logos. |
| 5:40–6:10 | Fast illustrated recap montage: Bruno icon → form icon → dashboard icon → graph icon → client-accept icon, quick cuts, upbeat pacing. | "Client reaches out. Worker visits. Owner tracks everything, explained, not just displayed. That's the whole loop, end to end, built and actually running." | This is the "act one is over" button — give it energy, almost like a mini-trailer beat. |
| 6:10–6:30 | Transition card: "...but we didn't stop there." Illustrated Bruno character grinning, holding up a tablet/phone. | "Now — we also got a little carried away and built something bigger." | |

## Part 2 — AR / 3D teaser

| Time | Visual | VO | Note |
|---|---|---|---|
| 6:30–6:50 | Illustrated phone mockup: a simple grid of four category icons (window, sliding bay, door, roller shutter), all full-color and equally available. | "The idea: Bruno's client picks a product category right on their phone. No typing. Windows, sliding bays, doors, roller shutters — pick one, and you're straight into the 3D view." | |
| 6:50–7:20 | Illustrated 3D-style window render (can be a stylized isometric illustration rather than an actual 3D engine render) slowly rotating, with small "face / left / right" pill-shaped controls. | "They get a real 3D model of the actual product — rotate it, check it from the side, see it properly before anyone shows up with a tape measure." | This is real, built, working — show it confidently even though the visual itself is illustrated rather than a literal render capture. |
| 7:20–7:40 | Illustrated price/VAT/payback "badge" with the numbers visibly ticking/updating as a product swap animation happens beside it. | "And watch the price, the VAT, even the payback time on energy savings — update live, pulled from the exact same pricing engine as the dashboard. Not a separate number made up for the demo — the same one." | "Same engine, not a separate fake number" is the credibility line — say it clearly. |
| 7:40–7:55 | Illustrated QR code graphic, then a second illustrated phone showing a simple scrollable carousel of product cards. | "Scan this, and anyone who wasn't on-site — a partner, a parent, whoever's footing the bill — can scroll through every option that was actually shown, on their own phone, after the fact." | Keep this as a clean illustrated QR + carousel, not a fake "scanning" animation that implies a live camera capture happened. |
| 7:55–8:05 | Illustrated phone mockup: the window model placed against a simple illustrated wall/room outline, anchored and to scale. | "And this isn't just a 3D viewer — point your phone at the wall, and it places the window right there, to scale, in your space." | |
| 8:05–8:10 | Final card: illustrated Bruno character, simple "thank you" text, no logos needed since nothing is being linked on screen. | "Bruno's copilot. Built, and — we think — actually useful. Thanks for watching." | Simple outro, no hard sell needed. Dropped the "deployed" claim from this line since the visual style no longer shows the live links directly — the deployment claim still lives at 5:10–5:40 where it's said explicitly in VO. |

---

## Honesty checklist (illustrated visuals don't get a pass on this)

- [ ] The QR/replay illustration (7:40–7:55) depicts scrolling a carousel, not a literal "phone camera scanning" animation that implies a real capture happened — that physical step has never actually been tested end-to-end.
- [ ] Every number in the kinetic-typography and badge scenes (12 clients, 99 quotes, €408K, the Gaudin figure, etc.) must still be re-verified against the live API before locking the final cut — illustrating a number doesn't exempt it from being true.
- [ ] Don't illustrate a platform/brand logo (Vercel, Fly.io, or anyone else's) — use generic iconography instead, since nothing here is an official partnership.

## Production notes (now that visuals are fully generated, not screen-captured)

1. **Character + style lock first.** Before producing any individual scene, lock the
   "Bruno" character design and the overall palette/line style in one reference sheet, so
   every later generation stays consistent — regenerating a wildly different-looking Bruno
   halfway through is the most common way this kind of video falls apart visually.
2. **Numbers still need re-verification**, even though nothing is screen-recorded —
   pull current values from the live API right before locking the final numbers into the
   kinetic-typography scenes.
3. **Audio-first timing.** The real audio clips exist now (see the locked-clips table
   above) — each scene's on-screen duration should be cut to match its real spoken clip
   length plus only the extra visual time that scene specifically needs, not the rough
   Time-column timestamps in the tables below. No scene should run longer just to hit a
   target total length.
4. Use the `hyperframes` skill/toolchain to actually assemble scenes + timing once assets
   exist; use local image-gen (Krea/ComfyUI) or HyperFrames' own generation for the
   individual illustrated assets themselves.
