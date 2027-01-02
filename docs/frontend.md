# Frontend — Vue app

The interactive UI lives in `server-frontend/` (Vue 3 + Vite). The FastAPI backend serves the built `dist/` folder in production.

---

## Requirements

- **Node.js 22.12+** (Node 22 LTS or Node 24; avoid attaching a debugger during `npm run build` — see below)
- `npm install` in `server-frontend/`

```powershell
.\scripts\build_frontend.ps1
# or
cd server-frontend
npm install
npm run build
```

Output: `server-frontend/dist/` (HTML, JS, CSS, service worker, PWA manifest).

### Build troubleshooting

If `npm run build` crashes after `✓ built` with a V8 / `v8_inspector` fatal error, VS Code’s **JavaScript Debugger** is usually attached to Node. Either:

- Run the build from a normal terminal (not **Debug**), or
- Use the provided build script (`node --no-inspect` is set in `package.json`)

---

## Development

```powershell
.\scripts\dev_app.ps1 -Install   # first time
.\scripts\dev_app.ps1
```

- Vite: http://localhost:5173 (proxies `/api` to `:8000`)
- API: http://localhost:8000

---

## Progressive Web App (PWA)

The app is installable as a PWA (`vite-plugin-pwa`).

| Asset | Purpose |
|-------|---------|
| `public/app-logo.svg` | Source logo (three card backs on dark background) |
| `public/pwa-*.png`, `maskable-icon-512x512.png` | Manifest icons |
| `public/apple-touch-icon-180x180.png` | iOS home screen |
| `public/favicon.ico` | Browser tab |

Regenerate PNG/ICO files after changing the logo:

```bash
cd server-frontend
npm run generate-pwa-icons
```

Requires `@vite-pwa/assets-generator` (dev dependency). Commit the updated files in `public/` before deploying.

Runtime caching (service worker) prefetches set icons from **mtg-vectors** (jsDelivr) and Scryfall SVG fallbacks for one year.

---

## Navigation

| Section | Default route | Sub-navigation |
|---------|---------------|----------------|
| **Favourites** | `/` | — |
| **Collection** | `/collection/all` | Catalog · Storage · Decks |
| **Print** | `/print` | Cards · Separators |
| **Sell** | `/sell` | — |
| **Settings** | `/settings/display` | Display · Sets · Sync · Backup · Profiles |

Storage views use `?view=gallery|table|breakdown`. Catalog uses `?view=gallery|table|stats` (table/stats need a specific set).

`/collection`, old `/stats`, and `/reports/*` URLs redirect into Collection or Settings as appropriate.

Stats history graphs start a new line on a copy-count change only when that snapshot’s average card price moves by 50 cents or more. Hovering a history graph snaps to the nearest day, draws a vertical guide, and shows that day’s series values. The tooltip stays fully visible, including when the graph sits under the sticky header. Clicking a day still sets the % baseline.

### Profiles

The switcher sits at the right of the top bar. Its colour is the active profile (`--profile-accent` stripe under the bar). Choosing another profile reloads the page so collection state cannot leak across profiles. The active id is kept per tab (`sessionStorage`) and the last-used id is remembered for new tabs.

`/profiles` is a full-screen picker with no app chrome. Settings → Profiles lists every profile.

Print lists, separator styles, breakdown chart layouts, and the saved page size are stored as `profile:<id>:<key>` in `localStorage`. Sidebar width, sort, and foil filter stay on the device. Existing values are copied into the first profile once.

API calls send `X-Profile-Id`. The client cache key includes the profile id, and `X-Cache-Epoch` is compared as the string `"<catalog>.<profile>"`.

---

## Favourites & home

`/` is the **Favourites** home. Sections appear in order: **Cards**, **Art styles**, **Sets**.

- **Cards** — collection-style card grid (print + finish); drag to reorder; Owned / All filter and shared sort controls
- **Art styles** — one horizontal scrolling gallery row per favourited style; drag rows to reorder
- **Sets** — links into catalog scoped to that set

Favourite ★ toggles on cards and sets appear on hover. Star art styles in the filter list. Right-click a set in the catalog set browser to favourite it.

Home **Risers** and **Fallers** show the same owned-single popularity flame as favourite cards. Favourite sets are listed as separate rows for each catalog-visible family member that is owned or starred, so a starred family root also shows its commander or eternal sibling. Rows are ordered by the absolute euro net, largest first. Each row shows that set’s owned count, the euro amounts for cards that rose and fell with the card counts in parentheses, and the net.

Home always shows all owned cards in favourites and favourite art styles, with moved cards first. Card rows show **Trend** and **Avg 1 day** when available. They emphasize the largest move and also show the other move inline when it goes in the opposite direction. Hover, focus, or tap a row's price-details chevron to see both last-sync price ranges and **vs Trend**, the gap between the two displayed prices. **Risers** and **Fallers** rank each print and finish once by its largest euro move across either metric. Set, art-style, and deck summaries show the two metrics separately.

Scoped `/changes` pages can switch day diffs between Cardmarket **Trend** and **Avg 1 day**. A finish is included in the sync data when either metric moved since the previous collection sync. The chosen detail metric is remembered on this device.

A set or deck price-change page (`/changes`) lists owned risers and fallers from the last sync in separate columns. On a set page, **Cards** is the default; **Art styles** groups those same moves. A mixed art style can appear in both columns, and opening it only shows cards that moved in that column’s direction, ranked by absolute euro change.

Owned singles on Home and Collection can show one to three flame icons next to the name. A Perfect streak uses larger rainbow flames when the last sync inferred a sale and sales were inferred on 7 or more days in a row. The icon is inferred from Cardmarket sale-average changes across the last 50 collection price syncs; Cardmarket does not publish sales volume. Settings → Display lists the Perfect streak, Hot, Active, Occasional, Quiet, and No data ratings. Same-day forced collection syncs each count as one of those 50. Unchanged sale averages are not stored again; missing syncs reuse the last known price. Opening a card page still refreshes that print, but it does not add another popularity snapshot. The card detail page splits the top row evenly between the card and **Cardmarket prices**. The Non-foil, Foil, and Etched titles in the Cardmarket prices table are clickable and switch the selected finish; the matching price column is highlighted. The price table and popularity graph stay side by side in that tile, including when the selected finish is not owned. An unowned finish keeps the chart frame and shows that no data is available because the card is not owned. The graph always plots Avg 1 day, with Low as a dark red line. When a line stays at the same price, only the first and last days of that run keep a data point. The Y-axis shows one tick below the lowest charted value and one tick above the highest, using the same rounded decimals as the other axis labels. A subtle dashed line follows Cardmarket Trend across those syncs; that line has no data points. Today's Cardmarket Avg 7 and Avg 30 can also be shown as dashed lines with no data points; those two lines start hidden. If the selected finish has a recorded purchase, a dashed line marks that paid price and the axis expands to include it; the purchase line also has no data points. Click a legend item to hide or show that line. Axis labels use two decimals when the charted prices are under €10, and one decimal otherwise. It keeps one point per day unless that day's Avg 1 day, Low, Trend, or sale signal changes. Hovering the chart draws a vertical guide and shows the tooltip for that day. The tooltip stays fully visible, including when the chart sits under the sticky header. Click a chart point to start the graph and the figures under it from that date; click the same start point again to restore the full history. Under the chart, the page shows median, low, high, range, standard deviation, variance, change, trend, and up/down move counts for the Avg 1 day points in the selected range. Click a Cardmarket strategy row to make it the default. The last click wins if several rows are chosen in a row. Show sync list opens the recent syncs in a modal. **Alternative versions** shrinks to its cards and **Previous & next numbers** takes the remaining width. Back is a compact control in the card title row. Owned copies always include a **Summary** tab so the finish overview stays reachable, including when only one copy is owned. The overview lists every owned finish; copies without a recorded purchase show **Unknown** for average paid.

---

## Set picker / set browser

Collection Catalog uses a horizontal set gallery (banner) with coloured set symbols. The filter sidebar shows the **full set name** for the active set.

The gallery shows **one card per family**, and by default only families with **owned cards** (plus the active set). **Favourite** sets appear first (with a divider); remaining sets show **year labels** and dividers when the release year changes. Use the navbar **Search sets** field to find any set already in the DB or on Scryfall (first 12 matches).

**Right-click** a set tile to favourite / unfavourite or **refresh** its Scryfall catalog (family siblings reload together; a spinner overlays the tile while refreshing). Load new families from **Settings → Sets**. Related set codes appear as **tags** only while that family is selected. On startup / first sets load, missing Scryfall auto-load siblings for tracked families are imported automatically.

Set gallery cards show **set code** and completion count (and a richer title when selected).

Set symbols use [mtg-vectors](https://github.com/Investigamer/mtg-vectors) with rarity tint from completion %; Scryfall monochrome SVG is used on load failure.

---

## Decks

**Collection → Decks** (`/collection/decks`; `/decks` redirects here). The deck browser sits above the selected deck. Use the subnav **Search decks** field to filter by deck name or commander name. **New deck** opens commander selection (also available at `/decks/build`). Table view uses the same compact manager-table styling as Catalog, with one line per card. The deck header, including Search, Color, Ownership, and Sort, matches Images and Stacks. The header stays fixed; the cards, stacks, overview, or table panel underneath scrolls. On Images and Stacks, the image-size percentage sits to the left of the view toggle. Image captions keep the set icon and card name on one line, with long names ellipsized. Card images use a black background so the rounded corners stay black. Hovering a card price shows the strategy breakdown in a tooltip that stays fully visible, including on Overview Top value cards.

---

## Collection filters

Filter sidebar (collapsible) on **Catalog** (including Catalog stats):

- **Set** — scope via the set browser; full name in sidebar
- **Art style** — list picker per set; pencil icon opens the inline art-style rules editor (`/collection/all?set=CODE&editArtStyles=1`)
- **Ownership / Finish** — compact button groups
- **Type / Colour / Sort** — Catalog gallery. Sort can be collector number, value, or popularity. Popularity defaults to highest first, then value descending; reversing the order also sorts value ascending. Storage uses the same popularity sort.
- **View mode** — Gallery · Table · Stats on the far right of the toolbar (`?view=`); table and stats require a specific set. Table columns include Popularity, which sorts the same way as the gallery.

Filter state is reflected in the URL query string where applicable (`?set=LTR&family=1&owned=…`).

---

## Set completion

Completion counts (owned / catalog) use **distinct base collector numbers** per set:

- **Serialized** prints (collector number ending in `z` / `Z`) are **excluded**
- Numbers are normalised to digits only (`014` and `14` count as one slot; `WTH-53` → `53`)

Implemented in `server-backend/collection/util/set_completion.py` and used by report/stats loaders.

---

## Set code aliases

`PLIST` is normalised to **PLST** everywhere (database and UI). Alias consolidation runs on schema init (`server-backend/collection/util/db_migrate.py`).

---

## Key frontend paths

```text
server-frontend/
├── public/              # static assets + PWA icons
├── src/
│   ├── components/      # SetPicker, SetGallery, FilterSidebar, …
│   ├── views/           # FavoritesHomeView, CollectionView, StorageView, Settings*View, …
│   ├── utils/           # format.js, setScope.js, favorites.js, mtgVectors.js, …
│   └── styles/app.css
└── vite.config.js       # Vite + PWA plugin
```
