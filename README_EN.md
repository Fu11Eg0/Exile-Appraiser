<p align="center"><img src="docs/icon.png" width="110" alt="Exile Appraiser"></p>

<h1 align="center">Exile Appraiser</h1>

<p align="center"><b>Prices on top of Path of Exile 2</b><br>
Ritual rewards · Precursor Tablets · Expedition and island rumours · Waystones</p>

<p align="center"><a href="README.md">Русский</a> · <b>English</b></p>

<p align="center">
<a href="../../releases/latest"><img src="https://img.shields.io/github/v/release/Fu11Eg0/Exile-Appraiser?label=version&color=d9a441"></a>
<img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2b6cb0">
<img src="https://img.shields.io/badge/PoE%202-league%20detected%20automatically-555">
</p>

<p align="center"><img src="docs/overlay_en.jpg" width="620" alt="Prices in the Ritual rewards window"></p>

The program **only looks at the screen**: it never presses keys for you, never reads the game's memory or files, and sends nothing anywhere. Prices come from [poe.ninja](https://poe.ninja) and the trade site.

## Contents
- [Install](#install)
- [Modes](#modes)
  - [Ritual — prices in the rewards window](#ritual)
  - [Tablets — rating on hover](#tablets)
  - [Expedition — Runeshape recipes and island rumours](#expedition)
  - [Waystones — summary and dangerous mods](#waystones)
  - [Bosses — what drops and what it is worth](#bosses)
- [The panel](#the-panel)
- [Hotkeys](#hotkeys)
- [Colours and thresholds](#colours-and-thresholds)
- [Where prices come from](#where-prices-come-from)
- [PC load](#pc-load)
- [Safety](#safety)
- [If something is wrong](#if-something-is-wrong)

---

## Install
1. Open **[Releases](../../releases/latest)** and download `ExileAppraiser-Setup-X.Y.Z.exe`.
2. Run it. If Windows shows “Windows protected your PC”, click **More info → Run anyway** (there is no paid certificate; updates are signed with the author's key).
3. In the game: **Options → Graphics → Display Mode → Windowed Fullscreen** — overlays are not visible in exclusive fullscreen.
4. A short beginner's guide opens on first launch. After that the program lives in the tray (price-tag icon next to the clock).
5. The interface follows the Windows language; switch it in the panel: **Advanced → Service → Language**.

New versions install themselves: the program checks GitHub at startup and every 6 hours, downloads the installer, verifies the author's signature and updates. Your settings are kept.

> **Game client languages:** English, Russian, German, French, Spanish, Portuguese, Japanese, Korean, Traditional Chinese and Thai. The language is detected automatically — from the game log and settings — or chosen in Service. Windows needs text recognition for that language (installed with the language: Settings → Time & language → Language); Windows has none for Thai, so only English item names are read there. Expedition works with the English client only for now. Ritual item recognition by pictures works with any client language.

---

## Modes
The panel has five modes on the left. Each has its own on/off switch, a short “how it works” and only its own settings. Turn off what you don't use — it then costs no time or resources.

<p align="center"><img src="docs/panel_home_en.png" width="640" alt="Home page of the panel"></p>

<a id="ritual"></a>
### 🔥 Ritual
**What it does:** in the Ritual rewards window (Favours) it puts a price on every item and colours its frame by value.

**How to use:**
1. Finish a ritual and open the rewards. The window is found automatically in any game language and resolution (1600×900 up to 4K).
2. Press **F6** — frames and prices appear on the items. Press again to hide.
3. Reroll — prices refresh by themselves. Close the window — the overlay disappears.

**Features:**
- **Everything poe.ninja prices:** uniques, omens, currency, runes, essences, soul cores, idols, lineage gems, fragments and more — over 1100 pictures.
- **Stacks:** the number in the cell corner is read and the whole stack is priced (“×5 1.2 div”).
- **Greater / Perfect orbs:** the II / III mark on the icon is read automatically; if not, a range with “?” is shown.
- **Hover price:** for an item without a label or with “?”, hover it — the name is read from the game tooltip and the exact price is placed on the cell (or “no price” if poe.ninja doesn't list it). It is remembered while the item stays in the cell.
- **Not enough tribute:** a valuable item on a red background gets ⏳, and “DEFER” appears under the window so you don't lose it to a reroll.
- **Deferred items, socketed items, faded and darkened pictures** are recognised too.
- **Uncertain matches** get “?”, and an expensive item with “?” doesn't play the jackpot sound — check it by hovering.
- **Animations:** frames appear in a wave, a jackpot gets a burst and a shine along its frame, valuable items softly “breathe”, a mythic (50 div+) shimmers like a rainbow. On a reroll the old prices fade while the new ones are counted.

<p align="center"><img src="docs/overlay_anim.gif" width="380" alt="Appear animation"></p>

**Auto-scan** (Ritual page):
- **After hotkey** (default) — press F6 once, then prices refresh by themselves after every reroll and purchase.
- **Always** — nothing to press: open the Ritual window and prices appear.
- **Off** — prices only on F6.

While the cursor is over the grid, auto-scan waits: the game tooltip hides part of the items. If the window changed while a scan was running (a reroll), the result is thrown away and the scan runs again — prices from the old set never land on new items.

<p align="center"><img src="docs/panel_ritual_en.png" width="560" alt="Ritual page"></p>

<a id="tablets"></a>
### 📜 Tablets
**What it does:** hover a Precursor Tablet in your stash, inventory or at a vendor and its rating appears under the game tooltip.

<p align="center"><img src="docs/tablet_en.png" width="520" alt="Tablet rating"></p>

- **Rating:** “★ JACKPOT” (1 div+, with sound), “good”, “average” or “common”, plus the price and the most valuable mods.
- **How it's priced:** from real instant-buyout trade listings. For every valuable mod combination (156 searches) the cheapest listings and the strength of their mods are stored. Your tablet is compared only with listings whose **every** mod is at least as strong as yours (10% Crystal is not compared with 6%). If all cheap listings are weaker, it says “from …”.
- **Freshness:** prices are collected on GitHub once a day and downloaded by the program automatically. The date and completeness are shown in the panel.
- **Irradiated — two marks:** “✓ FOR FARMING” tablets (Maxroll guide) and “✓ FOR EXPEDITION” (Fubgun guide). Both have buttons that copy a ready stash search string (Ctrl+F).
- **Stash search — F9, radial menu.** A sector for each league mechanic (Ritual, Expedition, Abyss, Delirium, Breach, Temple, Irradiated, Overseer) and “Maps”. Hover a mechanic to see valuable mod combinations with trade prices (updated daily); pick one and the app types it into the stash search (one key press — one action, like Exiled Exchange 2). “Maps” has waystones for tablet farming (T15+, waystone chance 100%+, effectiveness 29%+) and for Expedition — with 5% slack downwards. The centre is “all valuable” and “clear”. English client only.

<p align="center"><img src="docs/panel_tablets_en.png" width="560" alt="Tablets page"></p>

<a id="expedition"></a>
### 🧭 Expedition
**Runeshape Combinations (Runes of Aldur):** press **F6** in the recipe window — each row gets the reward price on the right, the best recipe is framed. Labels move with the rows when you scroll.
- Runes, currency, Flux, verisium and alloys — from poe.ninja. “Unique Ring” and other random uniques — the most expensive unique of that category and rough odds of getting it.
- A reward worth **1 div+** (the Fubgun guide says keep those) gets a gold jackpot frame with sound. The threshold is set on the Expedition page.

**Island rumours (logbook, Uncharted Waters window):** next to every rumour — a grade and what's there (“A+ Old Expedition · Frigid Bluffs”) plus a short note from the Fubgun guide (“worth taking”, “guaranteed Perfect Flux”, “not worth it”). The best rumour is framed.

<a id="waystones"></a>
### 🗺️ Waystones
**What it does:** hover a waystone and a short summary appears under the game tooltip — no price, only what matters for the decision.

<p align="center"><img src="docs/waystone_en.png" width="440" alt="Waystone summary"></p>

- **Summary:** tier and the main stats — monster effectiveness and rarity, item rarity, pack size.
- **For Expedition** (Fubgun guide): “✓ for Expedition” or “★ FOR EXPEDITION” — 8 mods and monster effectiveness matter most, then monster rarity. The line appears only when the map suits.
- **Dangerous maps:** a red “⚠ DANGEROUS” line with the reason. Tick what counts as dangerous for your build on the Waystones page. The list: monsters' extra fire / cold / lightning / chaos damage, resistance penetration, monster crits, reduced maximum resistances, less life and ES recovery, curses (Elemental Weakness, Enfeeble, Temporal Chains), extra projectiles, monster speed and damage.

<a id="bosses"></a>
### 👑 Bosses
**What it does:** hover a boss fragment or key (Breachlord Sac, Kulemak's Invitation, Calamity fragments, Origin Core, reliquary keys…) or a lineage support gem (Rakiata's Flow, Uul-Netol's Embrace and others) and a plate appears under the game tooltip: which boss it is, where to find it and its most valuable drops at current prices.

- Pinnacles: Arbiter of Ash, Arbiter of Divinity, Xesht, Kulemak, Olroth, Simulacrum, King in the Mists, Trialmaster.
- Anomalies and vaults with lineage gems: Manoki (The Jade Isles), Zahmir / Zarokh, Varloch / Avelyne, Ytzara / Maztli, Atziri, Hall of Reverence.
- The Bosses page lists every boss, most valuable first.
- GGG does not publish drop chances, so only the drop list and prices are shown, no percentages.

---

## The panel
Open it from the shortcut, by clicking the tray icon or with **F7**. The close button hides the panel to the tray — the program keeps working.

| Section | What's there |
|---|---|
| **Home** | Mode tiles with their status, indicators (game, price freshness, Ritual window, stacks, version), the last scan snapshot and quick actions |
| **Ritual / Tablets / Expedition / Waystones / Bosses** | The mode switch, “how it works” and that mode's settings only |
| **Prices** | All poe.ninja prices: search, categories, sorting, weekly change. Double-click copies the name for a stash search |
| **Hotkeys** | Change any combination; the program knows game and Windows shortcuts and warns about conflicts |
| **Look** | Panel theme, price currency (chaos, exalted, divine), 11 palettes or your own colours, thresholds. Share a palette as a code or a file. Live animated preview |
| **Advanced** → Overlay, Sound, League, Service | Overlay size 70–160%, compact mode, glow and pulse; jackpot sound; league and categories; language, autostart, updates, self-test, bug report |

## Hotkeys
| Key | Action |
|---|---|
| **F6** | Show prices (Ritual, Expedition). Press again to hide |
| **F7** | Open the panel |
| **Esc** | Hide prices |

**Exact check (optional).** On the Hotkeys page you can assign a key that makes the program press Ctrl+C in the game once: the game itself copies the full text of the item under the cursor, and the plate is built from it — no on-screen recognition. No key is assigned by default: the main mode works on hover, without pressing anything.

Selecting the area, refreshing prices and quitting have no key by default — they are buttons in the panel, and you can assign a key on the Hotkeys page. Keys are bound to physical buttons and work with any keyboard layout.

## Colours and thresholds
| Frame | When |
|---|---|
| 🌈 Rainbow, shimmering (mythic) | 50 div and more |
| 🟡 Gold ★, pulse, burst and sound (jackpot) | 2 div and more |
| 🟢 Green, softly “breathing” | 5c and more |
| 🔵 Blue | 1c and more |
| 🔴 Red | under 1c |
| ⚪ Grey | “no price” / “deferred” — not priced on poe.ninja |

Thresholds and colours are set on the Look page. A unique with several variants shows a “min–max” range. ▲▼ — the price went up or down over the week, “?” — worth double-checking.

## Where prices come from
- **Ritual, Expedition:** [poe.ninja](https://poe.ninja) — at startup and every 10 minutes. Offline, the last cache is used.
- **Tablets:** instant-buyout trade listings. Once a day GitHub Actions (Market daily, three parts in parallel) collects them and publishes a file to the `data` branch; the program downloads it at startup and every 3 hours. Listings older than two weeks and suspiciously cheap ones (bait, typos) are ignored. Your PC never queries the trade site and no browser is opened.

## PC load
- While the Path of Exile 2 window is not in front, the program **captures and reads nothing**.
- The Ritual scan compares pictures only in occupied grid cells; the heavy extra pass is time-limited. Text is read only when an item tooltip is next to the cursor.
- Animations run only while prices are on screen; idle load is close to zero.
- The program reads the game log (logs/Client.txt): there is no Ritual in towns and hideouts, so it does not look for the Ritual window there. Auto language detection also uses the log.

## Safety
- Screenshots and reading the game log only: no input automation, no memory reading, no changing game files. The one exception is the exact check, if you assign it a key yourself: one press of yours — one Ctrl+C in the game.
- Nothing is sent anywhere. A bug report is a zip on your desktop — you decide whom to give it to.
- Updates install only if the author's signature checks out. More in [SECURITY.md](SECURITY.md).

## If something is wrong
1. **Service → Self-test** — checks recognition of every item in the database.
2. **Service → Bug report** — a zip on your desktop with the log, settings and snapshots of the last Ritual scans (only that window; your user name in paths is replaced with “~”). Attach it to an [issue](../../issues).
3. If prices landed wrong, mention the approximate time: the program keeps snapshots of the last 8 scans.

---

<sub>MIT licence © 2026 **Fu11Eg0**. Russian item names and stat texts come from [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2) data (MIT, see [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)). An unofficial fan-made tool, not affiliated with Grinding Gear Games.</sub>
