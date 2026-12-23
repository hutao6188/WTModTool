/*!
 * WT 改模工具 · 更新日志译文（英文）
 * ---------------------------------------------------------------------
 * 与 index.html 里 CHANGELOG_PAGES 同序、同 34 页：
 *   v3.9.14 v3.9.13 v3.9.12 v3.9.11 v3.9.10 v3.9.9 v3.9.8 v3.9.7 v3.9.6.3.dev v3.9.3 v3.9.2 v3.9.1 v3.9.0 v3.8.9 v3.8.8 v3.8.7 v3.8.6 v3.8.0 v3.7.1 v3.7.0 v3.6.9 v3.6.8 v3.6.7 v3.6.6 v3.6.5 v3.6.4 v3.6.3 v2.9.0 v2.8.0 v2.5.2 v2.2.0 v2.0.4 v2.0.1 v1.1.2
 * 只翻文字：<h4>/<h5>/<ul>/<li>/<b>/<div class="announce">/<span class="tag ok"> 等标签与类名
 * 原样保留；<code> 里的路径 / 文件名 / 字段名不翻；版本号、日期、BR、数值不翻。
 * 由 index.html 的 clPageBody() / clPageDetail() 读取；中文模式不读本文件；
 * 本文件未加载或某一页缺失时自动回退中文原文（绝不空白）。
 * 术语沿用 i18n/data-en.js 的既有译法（载具 / 弹药 / 挂载 / 穿深 / 科技树 / 改装件 / 备弹 / 权重 …）。
 */
window.__I18N_CHANGELOG_EN=[
null,
null,
null,
null,
null,
null,
null,
`    <h4>v3.9.7 · 2026-12-15 </h4>
    <p>Highlights: <b>set the ammo count and you can actually fire that many</b> (ammo racks sync automatically), <b>ammo racks editable in the 3D view</b>, <b>one-click nesting rework</b>, <b>custom nukes stage 3 + QA nukes mounted</b>, <b>guidance conversion wrap-up</b>.</p>
    <ul>
      <li><b>Ammo / ammo-rack sync (fix297)</b>: the game only loads from <code>ammoStowages</code> slot capacities — <code>bullets</code> only drives the HUD/stat card and the initial fill target, and anything that does not fit is dropped. Editing only "Total ammo" used to end in "HUD shows 90, then it stops reloading". Now editing "Total ammo" <b>automatically redistributes every shells/charges slot count</b> (sum = new total, slot count / first-stage flags kept; multi-block racks like M1A2 / Tiger II H are summed; modification <code>effects</code> overrides are synced too); the multi-block "ready ammo" panel is fixed. Stale saves (Maus 680 vs 68, Tiger II H 7000 vs 268) align after editing the total once, or by pressing "sync ammo racks to total ammo" in the 3D view.</li>
      <li><b>Ammo racks editable in 3D</b>: in the 3D armor view enable "X-ray internals" → click a rack slot → the side panel shows an "Ammo rack" section: editable slot <code>count</code>, group total / total ammo, capacity-short★/excess tags, plus a one-click "sync ammo racks to total ammo".</li>
      <li><b>One-click nesting (fix296)</b>: ids are derived from the preset group name; collisions get a <code>_(2)</code>/<code>_(3)</code> suffix instead of failing with "id already exists"; empty hardpoints (e.g. F-15EX slot 9) are skipped; failures roll back; a "Clean old nesting leftovers" button clears old <code>zz_taowa*</code> junk; recycle-bin entries made in the same second no longer overwrite each other.</li>
      <li><b>Custom nukes (fix293/294)</b>: rockets/missiles can now be nuked too (all-type parents); real nuclear detonation template (nuclear FX / yield / pressure damage / cloud); TNT yield adjustable 1–10000 kt; QA nukes mounted: A-6E TRAM full preset <code>qa_nuke_bomb30</code> (30 kt bomb), A-26B full preset <code>qa_nuke_rocket50</code> (50 kt rocket).</li>
      <li><b>Guidance conversion (fix295)</b>: <code>air-weapon-seekers.json</code> refreshes after edits (Brimstone converted to IR is now recognised by the game); IR donors split into ground IR (AGM-65D) / AAM IR (AIM-9L), filtered by target domain, with a migration hint for old broken conversions.</li>
      <li><b>Fixes</b>: <code>fix_aces_acl.ps1</code> syntax error (ACL repair script); corrected docs (ammo-rack <code>count</code> = capacity, not "ready rack").</li>
    </ul>`,
`
<h4>v3.9.6.3.dev · 2026-12-13</h4>
<p>Highlights: <b>local MOD vehicles</b>, <b>Economy tab</b>, <b>historical BR rework</b>.</p>
<ul>
  <li><b>Local MOD vehicles (P1/P2)</b>: scans plaintext blk under <code>client/content/pkg_local</code>; new "MOD vehicles" tech-tree tab (flat cards/badge/read-only detail → editable). Edits write back to pkg_local (text blk serializer + auto backup <code>work/_mod_backups</code> + atomic write), no base-package install needed.</li>
  <li><b>Economy tab</b>: SL/RP multipliers, repair costs, economic rank, purchase prices (wpcost needs install; catalog applies immediately).</li>
  <li><b>Historical BR rework</b>: WWII 1.0-6.0 / Cold War 7.3-12.7 / Modern 13.0-15.0, BR grid x.0/x.3/x.7, all three modes equal, separate ocean/coastal naval ladders; async background + centered progress, catalog+wpcost dual write, backup/rollback.</li>
  <li><b>Ammo everywhere</b>: tanks/ships/SPAA (commonWeapons+effects), aircraft cannons (payload preset layer), aircraft pylon bombs/missiles (<code>pylon_bullets</code>).</li>
  <li><b>Fixes</b>: cannon smoke effects sync, cannon ammo preset layer, Qing-6 year, Tiger II pre-production year, service-year display, armor page cache (1.5s→8~25ms) + paging, MOD 3D model lookup (pkg_local/res).</li>
  <li>New "Assets" card on vehicle detail: AVIF/SVG/DDSx metadata + event/exclusive text (read-only).</li>
</ul>
`,
null,
null,
null,
null,
null,
null,
null,
null,
`
    <h4>v3.8.0 · 2026-12-09 <span class="tag ok">Latest</span></h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Loadout page reworked: a <b>15-column hardpoint matrix</b> (rows = preset groups, columns = hardpoints, placed symmetrically by tier, in gray / green / bright states) + hover parameter cards + a per-hardpoint expanded view; <b>preset groups can be created and deleted</b>, and adding ammunition to one recomputes weaponmask automatically. Also fixed ammunition Chinese names, diagram orientation and the duplicate tooltip box.</p>
    </div>
    <h5>New (2026-12-09)</h5>
    <ul>
      <li><b>Loadout overview matrix</b>: a fixed 15-column grid, columns = hardpoint positions (mapped from the <code>tier</code> offset +7~−7, left wingtip → centerline → right wingtip), rows = preset groups. Three cell states: bright = mounted, green = free and mountable (click "+" to add), dark gray = this aircraft has no such hardpoint. The first column and the header are frozen, and the grid scrolls vertically.</li>
      <li><b>Hover parameter card</b>: hovering an icon shows ammunition details (category, mass, length / caliber, charge, velocity, range, overload, engine, blk path), with names taken from the official Chinese names.</li>
      <li><b>Expanded view</b>: click a preset name to expand it and list that group's loadout hardpoint by hardpoint (in physical order, <b>empty hardpoints are listed too</b>); you can "Add" right there.</li>
      <li><b>Preset groups can be created / deleted</b>: "+ Preset group" really creates a fully empty group (writing <code>unit blk</code>'s <code>weapon_presets</code>, <code>weaponPresets/&lt;名&gt;.blk</code> and wpcost's <code>weapons/&lt;名&gt;</code> at the same time); groups can be deleted (the default group is protected); adding or removing ammunition in a cell recomputes <code>weaponmask</code> automatically.</li>
      <li><b>Diagram</b>: added a "front (nose to tail)" view, fixed the top-view axes (the whole aircraft used to lie on its side by 90°), and excluded exhaust / burn effect nodes (<code>jet_flame</code>, <code>fire1_*</code>) so the outline no longer grows a flame tail.</li>
    </ul>
    <h5>Fixes (2026-12-09)</h5>
    <ul>
      <li><b>Ammunition Chinese names</b>: the Chinese name of loadout entries used to be generated only for pylons (container), so ordinary bombs / missiles were missing it (70 of the 121 A-10A entries showed internal IDs); now every entry is looked up in the official weapon-name table, 452 / 452 hit.</li>
      <li><b>Duplicate tooltip</b>: loadout cells had both the native <code>title</code> and the custom parameter card attached, so hovering popped up two boxes; the native title has been removed.</li>
      <li><b>Armor note leaking across pages</b>: the title helper shared by all aircraft pages hard-coded the "armor is a material class" note, so the loadout / ammunition / power pages each carried an armor note at the top; it now stays only on the armor page.</li>
      <li><b>Cell size</b>: loadout cells are one step larger (109×64) and icons are 54×39, so they are easier to read.</li>
    </ul>`,
`
    <h4>v3.7.1 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Fixes "the in-game card does not change after editing the BR": saving a BR now writes both the matchmaking logic and the card-display data.</p>
    </div>
    <h5>Fixes (2026-12-08)</h5>
    <ul>
      <li><b>BR display out of sync</b>: the BR lives in two client-side data sets — <code>data/unit-catalog.json</code> drives the matchmaking logic, while <code>economicRank*</code> in <code>char.vromfs.bin</code> drives the vehicle card / tech-tree display. Previously only the former was written, so the matchmaking value in the top-right corner changed while the card kept the old value. Saving now also writes <code>economicRank*</code> via inverse calculation (including aircraft ground-realistic <code>economicRankTankHistorical</code> / <code>economicRankTankSimulation</code> and naval <code>economicRankShip*</code>).</li>
      <li><b>battleRating and arcade linkage</b>: across all 3490 vehicles these two values are identical in testing, so writing them separately produced contradictory data; now writing either one syncs both (if both are filled and conflict, battleRating wins with a notice).</li>
      <li><b>Case-insensitive matching</b>: when the case of the unit key in <code>wpcost.blk</code> differs from the catalog (e.g. <code>Tiger</code> vs <code>tiger</code>), the entry is still located correctly.</li>
      <li><b>Visible sync failures</b>: when the wpcost entry or the field for that mode cannot be found, it is no longer silent — a note is returned and saving shows "logic written, card not synced".</li>
    </ul>`,
`
    <h4>v3.7.0 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Aircraft ground-realistic weight can now be edited independently; the changelog now supports English / Japanese / Korean / Russian; the 40-vehicle installer now merges model descriptors.</p>
    </div>
    <h5>New / Fixed (2026-12-08)</h5>
    <ul>
      <li><b>Independent ground-realistic weight editing</b>: the weight page adds independent inputs for "ground / fleet weight (battleRatingsByMode)" (ground realistic army.realistic / ground simulator army.simulator / naval arcade / realistic fleet.*), no longer force-synced with the air-battle weight.</li>
      <li><b>Four-language changelog</b>: all 14 changelog pages are translated into English / Japanese / Korean / Russian and follow the language switch; a missing page falls back to Chinese.</li>
      <li><b>Complete model descriptors for the 40-vehicle installer</b>: install_worker now merges dynModelDesc (fills in missing entries only, never overwrites), fixing model-loading crashes such as vn_20.</li>
    </ul>`,
`
    <h4>v3.6.9 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Switchable interface font (SimSun / FangSong / KaiTi / DengXian …), 3 ammunition-editing bugs fixed, plus a new "restore carry ammo" and a fix for equipment modifications missing their prerequisite.</p>
    </div>
    <h5>New / Fixed (2026-12-08)</h5>
    <ul>
      <li><b>Interface font switching</b>: "⚙ More → Font" offers seven choices (language default / SimSun / FangSong / KaiTi / DengXian / STSong / Microsoft YaHei), and the choice is saved persistently.</li>
      <li><b>Ammunition-editing fixes</b>: changing carry ammo no longer deletes other ammunition types by mistake (written precisely by modKey); reverting to a number now saves correctly (data-orig refresh no longer depends on the changed class); the "Restore" entries are tidied up (↺ Restore = the vehicle itself; for ammunition use "Restore this weapon's original").</li>
      <li><b>New "restore carry ammo"</b>: next to carry ammo on the ammunition page, one click restores ammoCount/maxCount to vanilla; only these two numbers are touched, no other ammunition types.</li>
      <li><b>Equipment modifications without prerequisites</b>: equipment modifications such as laser rangefinder / night vision left reqModification in place, so they stayed locked and could not be installed; fixed.</li>
      <li><b>Green-water (coastal) empty tech-tree fix</b>: the water-zone mapping mistook "green water" for "blue water", leaving the coastal tree blank; corrected to "green water / coastal → boats".</li>
    </ul>`,
`
    <h4>v3.6.8 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>New on the vehicle parameter page: <b>one-click restore</b>, which puts parameters changed on the vehicle's own body back to vanilla.</p>
    </div>
    <h5>New (2026-12-08)</h5>
    <ul>
      <li><b>One-click vehicle restore</b>: in the parameter editor every vehicle gets a "↺ Restore" button that in one click puts fields changed on that vehicle's own body (unit blk) back to vanilla; for vehicles added by the mod (not present in the base package) the button is grayed out with the hint "no original to restore".</li>
      <li>Restore goes through the same "pending changes" pipeline: clicking restore creates pending changes, then "Save and install" applies them; per-field diff counting follows the same "one item per changed field" rule.</li>
    </ul>`,
`
    <h4>v3.6.7 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>This release completes <b>localization into English / Russian / Korean / Japanese</b> and fixes a series of localization and stability bugs.</p>
    </div>
    <h5>New / Fixed (2026-12-07)</h5>
    <ul>
      <li><b>Server-side four-language logs</b>: status-bar logs are emitted by the server already localized (ja/en/ru/ko); the frontend no longer translates them, eliminating the "Chinese/Japanese flicker" and gaps in the word tables.</li>
      <li><b>Japanese dual-notation fix</b>: the bug where switching between "traditional terminology / modern terminology" did not refresh is fixed; aileron / elevator / rudder / flap now switch correctly between 補助翼/昇降舵/方向舵/襟翼 and エルロン/エレベーター/ラダー/フラップ.</li>
      <li><b>Word tables for English / Russian / Korean</b>: added data-wordmap-en/ru/ko.js; table names (ammunition type / charge, tech-tree layout, vehicle category …) are now covered in all four languages.</li>
      <li><b>Official table normalization</b>: zero-width spaces, flag glyphs and quotes are stripped from the game's lang/units.csv, greatly improving lookup hit rates for vehicle / weapon names (e.g. 豹式坦克D型 → Panther D, 虎式坦克E型 → Tiger E, 30 毫米 阿登 Mk 4 机炮 → 30 mm ADEN Mk.4 cannon).</li>
      <li>Fixed the status-bar / bottom-bar glitch where text showed in Chinese first and was translated afterwards (translation now syncs the moment text is written).</li>
      <li>Fixed the "N changed" badge freezing the preview panel when clicked (a MutationObserver re-entrancy infinite loop).</li>
      <li>Fixed the traceback log spam when the browser drops the server connection.</li>
    </ul>`,
`
    <h4>v3.6.6 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Fixes two critical issues in the <b>40-vehicle new-vehicle install package</b> and adds game-directory migration support.</p>
    </div>
    <h5>Bug fixes (2026-12-07)</h5>
    <ul>
      <li>Fixed grpcache truncation in the new-vehicle install package: after installing the 40-vehicle package the game started with FATAL "Corrupt file aces.grpcache.bin"; the correct cache length is now dataStart + max(relative off2) + 8 (not u32@0x08).</li>
      <li>Fixed the new-vehicle install package's 54 dependency blk files still being in 2.62 format (not re-encoded), which produced garbled data when injected into 2.61; all of them are now re-encoded as self-contained FAT (0x01).</li>
      <li>Game-directory migration: config.json can point to the new unpacked location (including deep nesting), with automatic detection as a fallback.</li>
    </ul>`,
`
    <h4>v3.6.5 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>This is a <b>stability-fix release</b>: twin-engine aircraft engine counts and the flight-model file pointers of some vehicles.</p>
    </div>
    <h5>Bug fixes (2026-12-06)</h5>
    <ul>
      <li>Fixed incorrect engine counts for some twin-engine aircraft (twin-engine types such as F-15EX / J-15 / Su-35S were recognized as single-engine, leaving the Power page incomplete).</li>
      <li>Fixed wrong flight-model file pointers for 17 vehicles (including the whole F-35A family, J-35, J-15, Su-35S and other new vehicles; the Power / Aerodynamics pages previously had no data).</li>
      <li>The previous release (v3.6.4) added the Japanese interface and localization with real military / aviation terminology; this one is a stability fix.</li>
    </ul>`,
`
    <h4>v3.6.4 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>Added <b>Japanese interface</b> (full localization, terminology aligned with the official Japanese localization and real military terminology).</p>
    </div>
    <h5>Japanese interface</h5>
    <ul>
      <li>Switch <b>Chinese / Japanese</b>, or visit <code>?lang=ja</code>.</li>
      <li>Japanese mode renders with Japanese fonts; kanji glyphs conform to Japanese conventions.</li>
      <li>Terminology calibrated against the official Japanese WT localization (35,637 references) and Japanese military literature.</li>
      <li>The Chinese interface is unchanged.</li>
    </ul>`,
`
    <h4>v3.6.3 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">[Update notice]</p>
      <p>This is a <b>bug-fix release</b>: fixes issues related to ground vehicles, vessels, equipment injection, and UI state; it also retains the earlier UI and operation revamp (see below).</p>
    </div>
    <h5>Bug fixes (2026-12-06)</h5>
    <h5 class="cld-sub">1. Ground vehicles</h5>
    <ul>
      <li>Fixed some tanks showing empty armor material and structural strength (about 24,000 locations).</li>
      <li>Fixed some tanks' smoke grenades being misjudged as "no projected smoke grenades" (21 tanks).</li>
      <li>Fixed add-on armor parts not being displayed (843 tanks, about 4,500 locations).</li>
      <li>Corrected the meaning of the "top speed" field to avoid the mistaken belief that raising it increases speed.</li>
    </ul>
    <h5 class="cld-sub">2. Vessels</h5>
    <ul>
      <li><b>Completed the display of vessel torpedoes, naval mines, depth charges, mortars, and anti-submarine rockets</b> (previously missing entirely): these weapons are in the <code>units/ships/weaponPresets/*.blk</code> Weapon entries, grouped by triggerGroup into "Torpedo / Naval mine / Depth charge / Mortar / Rocket"; multiple preset variants are auto-deduplicated.</li>
      <li>Removed non-vehicle entries such as wrecks and decorations from the vehicle list (previously opening them returned 404).</li>
    </ul>
    <h5 class="cld-sub">3. Equipment injection</h5>
    <ul>
      <li>Fixed equipment residue after unchecking and accidental deletion of factory equipment; factory equipment is marked "Factory" and can be restored in one click.</li>
    </ul>
    <h5 class="cld-sub">4. UI state</h5>
    <ul>
      <li>Fixed unsaved changes being discarded when saving fails.</li>
      <li>Fixed the display not matching the edit target when quickly switching vehicles.</li>
      <li>Fixed cached data being mixed when rapidly clicking vehicles.</li>
      <li>Fixed duplicate modification counting, UI cache not refreshing after install, and some load failures showing no prompt.</li>
    </ul>
    <h5>Experience improvements (2026-12-06)</h5>
    <ul>
      <li><b>Ballistics comparator</b>: "Distance / Impact angle" is now pinned at the top with both fields on the same line, and supports direct entry of any value (not limited by the slider maximum); all curves / 3D surfaces support hovering to read the value at that point (distance / angle / penetration, A/B comparison); "Penetration vs distance / impact angle" no longer uses a cos approximation, instead using the game's <b>slope_effect</b> table to compute sloped penetration (target armor thickness adjustable); the charts and surfaces mark the current distance / angle position; when 2 or more rounds are selected, an additional "overlay comparison" 3D plot is provided (two columns wide, neatly laid out for 4-round comparison); an A − B difference curve is added below "bar comparison", and the penetration vs distance / impact angle / ballistic-diagram plots can each also enable the difference curve (vertical axis scaled by the maximum difference); the 3D plot supports an "Enlarge" button to open a standalone large window, view rotation, bar-chart mode (bar width adjustable) and grid density adjustment; readings are fixed at the top-right and do not block the plot; the overlay plot's current/hovered reading lists the penetration of all selected ammunition at that coordinate at once; a new "normalization / sloped penetration" table is added: target armor thickness is adjustable, and for each round the slopeEffectPreset is looked up to show x / M / theta_eff / dtheta / k / penetration after slope, with all angle curves, bar comparisons, and 3D/bar charts uniformly using this table.</li>
    </ul>
    <h5 class="notice-red">I. Important note: future updates focus on 0.9.5+</h5>
    <ul class="notice-red">
      <li>Future adaptation and new features prioritize <b>0.9.5+ (WOP 0.9.5+ / engine 2.61.0.11)</b> as the primary target.</li>
      <li><b>Compatibility with 0.9.5 is no longer guaranteed</b>- not that it stops working, but new features / fixes may depend on 0.9.5+ field conventions, and a few features may fail on 0.9.5.</li>
      <li>0.9.5 users: may keep using <b>v2.9.0</b> (fully functional); if a feature is abnormal after upgrade, roll back to v2.9.0.</li>
      <li>The first launch after upgrade rebuilds the cache, showing "Syncing data..." meanwhile; it returns to normal once complete.</li>
    </ul>
    <h5>II. UI: entry de-duplication, hierarchy re-arrangement</h5>
    <ul>
      <li><b>Removed 4 duplicate entries</b>: nation selection (one in the filter row and one in the empty state → keep only the filter row), view switching (one in the top bar and one in the icon bar → keep only the top bar), settings (one in the top bar and one in the icon bar → moved to the bottom of the icon bar), top-right hint line (plain text → removed).</li>
      <li><b>Color scheme and hierarchy</b>: light and dark themes unified to semantic colors; title / body / secondary text distinguished in three levels; cards use rounded corners + light shadow + thin outline.</li>
      <li><b>Primary/secondary actions</b>: "Save and install to game" = solid primary button, "Stop" = danger-colored outline, distinguishable at a glance.</li>
      <li><b>Empty-state guidance</b>: guidance text is shown when no nation is selected, instead of a large blank area.</li>
    </ul>
    <h5>III. Operation logic: 3D view reworked</h5>
    <ul>
      <li><b>Filtering keeps only one dimension</b>: "Part" 6 items (hull / turret / gun mantlet / add-on armor / internal parts / other), each showing the layer count.</li>
      <li><b>"Layer" leaves filtering</b> and only serves as a render legend; cross-filtering is moved into the collapsed advanced options by default.</li>
      <li><b>Filtering and highlighting fully separated</b>: single-click highlights, clicking the same block or blank space cancels, double-click highlights and zooms.</li>
      <li><b>Real-time count + one-click filter reset</b>: see "Showing N/M · K filtered out" at any time.</li>
      <li><b>Complex armor drill-down</b>: aggregated by part; more than 8 layers collapsed by default; expanding shows each layer's thickness, mass, and material.</li>
      <li>Operation steps: viewing a specific part's armor <b>4 steps → 1 step</b>; canceling highlight from "no entry" → <b>1 step</b>; resetting all filters <b>up to 11 steps → 1 step</b>.</li>
    </ul>
    <h5>IV. Operation logic: pending changes previewable and reversible</h5>
    <ul>
      <li>The top-bar "N changed" is now a clickable entry: it lists "field path · original → new · owning vehicle" item by item.</li>
      <li>Supports <b>individual undo</b> / <b>Undo all</b>; operates only on memory, not game files.</li>
    </ul>
    <h5>V. Operation logic: part descriptions and visibility</h5>
    <ul>
      <li>The armor page adds "Location" and "3D" columns: <b>Chinese name + on-vehicle location</b>; marks <code>3D visible</code> / <code>3D visible*</code> (name-family match)/ <b>No independent model</b> (the game data itself has no geometry).</li>
      <li>Supports "only show what 3D cannot see" filtering. Tested: AH-64E 21/42 visible, 21/42 without model; M1A2 SEP 356 visible / 254 without model.</li>
    </ul>
    <h5>VI. Responsiveness</h5>
    <ul>
      <li><b>Optimized data-loading speed</b>: cold start, post-install rebuild, and second launch are all markedly faster; data parsing is now parallel, a local cache is added, and it auto-rebuilds after archive updates.</li>
      <li>Exact times vary by machine configuration and game data size; fixed values are not stated in this notice (see "Details" for full measurements).</li>
      <li>Added a "Syncing data... N%" progress prompt so long tasks are no longer feedback-free.</li>
    </ul>
    <h5>VII. Other changes (brief)</h5>
    <ul>
      <li>Added pending-changes preview; refined ammunition classification (371 iron bombs / 93 guided bombs / 20 countermeasures, etc.).</li>
      <li>Aircraft gain a "Power" page with engine, mass, and <b>thrust-to-weight auto-linkage</b>.</li>
      <li>Cross-nation / custom vehicles can be managed and removed together at the top of the tech tree.</li>
      <li>Pylon library 899/905 and ammunition 2265 entries have complete icons.</li>
      <li>Fixed 8 issues reported by players (see "Details").</li>
    </ul>
    <h5>VIII. Acquisition</h5>
    <ul>
      <li>Completely free; any paid sale is a scam. A one-click installer is provided that auto-deploys and starts after selecting a directory.</li>
      <li>Author: Afdian-Anonymous　|　Support: <a href="https://ifdian.net/a/WarThunder_free_mod" target="_blank" rel="noopener">ifdian.net/a/WarThunder_free_mod</a></li>
      <li>For local offline use only; do not use for online battles.</li>
    </ul>
    <p class="sign">Release: Afdian-Anonymous · 2026-12-06</p>
  `,
`
    <h4>v2.9.0</h4>
    <ul>
      <li>Navigation: a new first-level icon bar on the left (Vehicles/Ammunition/Custom/Cross-nation/Backup/Settings), with a top breadcrumb showing the full hierarchy path (unit modification · ground · nation · vehicle · tab).</li>
      <li>Tabs are grouped into "Power / Armor / Firepower / Other" blocks; clicking a block shows only that group's tabs.</li>
      <li>Description collapsing: long descriptions are collapsed into a small blue question mark shown on hover; native browser tooltips no longer pop up repeatedly.</li>
      <li>Safety: global numeric validation (NaN / oversized values rejected outright to prevent corrupting the game); unsaved-change close warning + 30-second auto-save to memory; multi-version rollback reuses the backup system.</li>
      <li>Adaptation: the sidebar/ammunition grid adapt to the screen, supporting 1080P / 2K / 4K and 16:9 / 16:10 / 4:3.</li>
      <li>Fixed: helicopter 3D (model in heliaircrafts.grp), page-switch error during asynchronous 3D decoding, and id collision between watermark and bottom mask.</li>
      <li>Removed the standalone "change nation" button (unified through cross-nation copy).</li>
      <li>Author: Afdian-Anonymous.</li>
    </ul>`,
`
    <h4>v2.8.0</h4>
    <ul>
      <li>New: gun depression / horizontal traverse editing (common to tanks and anti-air vehicles with turrets).</li>
      <li>New: cross-nation copy — copy a vehicle into another nation's premium section (change nation / Golden Eagles).</li>
      <li>New: vehicle data cache (multiple consecutive edits open instantly without loss), install progress bar + step feedback.</li>
      <li>Fixed: vromfs case bug (flightmodels collision causing crash, root-fixed); pitch angle serialization loss.</li>
      <li>Fixed: 292 APFSDS missing rounds, me_264 engine count, page-switch race, intermittent .dict install failure, tool lock file, garbled text, aces permissions.</li>
      <li>Note: turretless fixed-gun vehicles (Stubborn Emil, etc.) have depression limited by the upper-front armor model; the UI marks this.</li>
    </ul>`,
`
    <h4>v2.5.2</h4>
    <ul>
      <li>New: custom weapons (donor four-column drawer classification + search, charge drawer, normal/atomic modes, auto-collapse, id hint).</li>
      <li>New: custom-weapon local recipe persistence, survives tool restart; player custom weapon category always visible under hardpoint "+ Ammunition".</li>
      <li>Fixed: ammunition library/catalog cache not invalidated on change; _user copy classification; empty donor button text; four-column ownership determination.</li>
    </ul>`,
`
    <h4>v2.2.0</h4>
    <ul>
      <li>New: new belt (rebuild by ammunition type + count from an existing belt, can be set as belt feed).</li>
      <li>New: magazine length (bulletsCluster), aircraft engine and mass, auto-match linkage by power.</li>
      <li>Fixed: root cause of the loadout not taking effect — uppercase new-member paths made the engine unable to read them; now forced to lowercase on write.</li>
      <li>Fixed: wpcost ledger, replace/pylon-swap sync, deletion cleanup, F-4 loading, whole-category ammunition missing, vehicle ammunition capacity unification.</li>
      <li>Optimized: removed startup warm-up + ammunition library disk cache, UI no longer stutters.</li>
    </ul>`,
`
    <h4>v2.0.4</h4>
    <ul>
      <li>Fixed: loadout changes not taking effect (new ammunition not packed, wrong hardpoint ledger key name, replace not synced, deletion residue).</li>
      <li>Fixed: F-4 series loadout page could not open.</li>
      <li>New: hardpoint size-limit hint, loadout preset icon row.</li>
      <li>Optimized: fire-control computer distinguishes CCIP/CCRP/EEGS (air-to-air autocannon lead).</li>
      <li>New: loadout preset pod dependency (must also mount a certain pod) is marked in the UI; new presets auto-inherit the dependency.</li>
      <li>New: total ammunition allocation — set the carry amount per gun or fill a total to divide evenly (rounded up automatically with a notice when not divisible).</li>
      <li>Optimized: carry amount/rate-of-fire inputs get separate labels and descriptions; rate of fire shown in rounds/min.</li>
    </ul>`,
`
    <h4>v2.0.1</h4>
    <ul>
      <li>New: tech tree interface.</li>
      <li>New: tech tree / list view switching.</li>
      <li>New: smoke system panel (projected smoke grenades, gun-launched smoke, engine smoke).</li>
      <li>New: vehicle group display-name localization.</li>
      <li>Optimized: adaptive tech tree layout.</li>
      <li>Optimized: premium vehicles marked with a gold background.</li>
      <li>Optimized: added separators between rank bands.</li>
      <li>Fixed: loadout preset (legacy format) parse error.</li>
    </ul>`,
`
    <h4>v1.1.2</h4>
    <ul>
      <li>New: electronic equipment injection.</li>
      <li>New: free mounting.</li>
      <li>New: hardpoint conflict detection.</li>
      <li>Optimized: pylon names localized.</li>
      <li>Optimized: loadout deletion and clearing.</li>
      <li>Optimized: refresh preserves current state.</li>
      <li>Optimized: install time.</li>
      <li>Fixed: loadout modifications could not take effect.</li>
      <li>Fixed: electronic equipment injection not taking effect.</li>
      <li>Fixed: laser rangefinder could not be checked.</li>
      <li>Fixed: loadout displayed empty, composite pylon mis-displayed as a parallel item.</li>
      <li>Fixed: barrel not auto-correcting after laser ranging.</li>
    </ul>`,
];
/* 同一页的「详情」二级弹窗正文（只有 v3.6.3 有详情），其余页为 null；与 CHANGELOG_PAGES 同序 */
window.__I18N_CHANGELOG_DETAIL_EN=[
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
null,
`
    <h5>v3.6.3 bug fixes (2026-12-06)</h5>
    <h5 class="cld-sub">Ground vehicles</h5>
    <ul>
      <li>Fixed some tanks showing empty armor material and structural strength (about 24,000 locations).</li>
      <li>Fixed some tanks' smoke grenades being misjudged as "no projected smoke grenades" (21 tanks).</li>
      <li>Fixed add-on armor parts not displayed (843 tanks, about 4,500 locations).</li>
      <li>Corrected the meaning of the "top speed" field.</li>
    </ul>
    <h5 class="cld-sub">Vessel</h5>
    <ul>
      <li>Completed the display of torpedoes, naval mines, depth charges, mortars, and anti-submarine rockets: parse <code>units/ships/weaponPresets/*.blk</code> 's <code>Weapon</code> entries, group by <code>triggerGroup</code> into "Torpedo / Naval mine / Depth charge / Mortar / Rocket"; the same physical launcher is counted once across multiple preset variants.</li>
      <li>Removed non-vehicle entries such as wrecks and decorations (debris / fishboat / buoy / giftbox) from the vehicle list, fixing the error on open.</li>
    </ul>
    <h5 class="cld-sub">New ammunition</h5>
    <ul>
      <li>Fixed false integrity report after installing lang changes <code>client\\lang.vromfs.bin</code> mismatch: install manifest sync <code>langSHA256</code> / <code>langSize</code>.</li>
      <li>Fixed "New belt" defaulting to <code>&lt;default&gt;</code> as source causing failure: default now uses the first named section, and the server also falls back to section.</li>
      <li>Fixed single-round registration having only <code>additiveBulletMod</code> with the gun file lacking a same-named section, the game reporting <code>not found bullets</code>: registration auto-creates a same-named section (containing the newly copied round).</li>
      <li><code>bulletCount</code> Default empty, inherits source round;<code>isBulletBelt</code> default follows the original gun state; corrected the "Merge into belt" wording.</li>
    </ul>
    <h5 class="cld-sub">Equipment injection / UI state</h5>
    <ul>
      <li>Fixed residue after unchecking equipment and accidental deletion of factory equipment; factory equipment can be restored in one click.</li>
      <li>Fixed state issues: changes discarded on save failure, display mismatch on rapid vehicle switching, cached data mixing on rapid clicks, duplicate modification counting, and cache not refreshing after install.</li>
    </ul>
    <h5 class="cld-sub">Ballistic comparator (experience improvements)</h5>
    <ul>
      <li>Distance / impact angle pinned on the same top line, with direct entry of any value; 3D penetration surface reads point values on hover, and the surface's distance / angle axis ranges are freely adjustable.</li>
    </ul>
    <h5>I. New features (earlier versions)</h5>
    <h5 class="cld-sub">1. Pending-changes preview and individual undo</h5>
    <ul>
      <li>The top-bar "N changed" becomes a clickable entry opening details of all pending changes: each shows "field path · original → new · owning vehicle".</li>
      <li>Supports <b>individual undo</b> (after undo the field reverts and disappears from the pending list) and <b>Undo all</b>; operates only on memory, not game files.</li>
    </ul>
    <h5 class="cld-sub">2. Refined ammunition classification</h5>
    <p>The global ammunition library and mount dialog are reclassified:</p>
    <table>
      <thead><tr><th>Category</th><th>Quantity</th></tr></thead>
      <tbody>
        <tr><td>Iron bombs (free-fall)</td><td>371</td></tr>
        <tr><td>Guided bombs</td><td>93</td></tr>
        <tr><td>Cluster bomb</td><td>7</td></tr>
        <tr><td>Rocket-assisted bombs</td><td>16</td></tr>
        <tr><td>Nuclear bomb</td><td>5</td></tr>
        <tr><td>Depth charge (anti-submarine)</td><td>41</td></tr>
        <tr><td>Countermeasures</td><td>20</td></tr>
      </tbody>
    </table>
    <p>Guided bombs can be further filtered by infrared / TV / laser / GPS.</p>
    <h5 class="cld-sub">3. Aircraft power and thrust-to-weight linkage</h5>
    <ul>
      <li>Aircraft and helicopters gain a "Power" tab: engine power and thrust, empty / takeoff / full-fuel / oil weight, and sortie fuel.</li>
      <li><b>Thrust-to-weight ratio (T/W) computed in real time</b>, supporting "engine only / mass only / split halfway" three auto-match linkage modes; the former "Aerodynamics" page keeps only aerodynamic coefficients.</li>
    </ul>
    <h5 class="cld-sub">4. Cross-nation and custom vehicle management</h5>
    <ul>
      <li>These copies are generated on the fly by the game's mod_loader at startup and are not in the original shop.blk; forcing them into the tech tree would overlap and cross-wire with other vehicles. A separate "Custom / Cross-nation vehicles" bar is therefore provided at the top of the tech tree.</li>
      <li>Each card shows the category badge, nation, type, rank, BR, and donor side view; supports <b>individual removal</b> and <b>remove all</b> (with a second confirmation).</li>
      <li>Removal also cleans up: vehicle list entries (rewritten per mod_loader version, including 0.9.5 fallback copies), unreferenced native blk, and residual economy and shop lines.</li>
    </ul>
    <h5 class="cld-sub">5. Armor part descriptions and 3D visibility</h5>
    <ul>
      <li>The armor page adds "Location" and "3D" columns: each part shows <b>Chinese name</b> and <b>on-vehicle location</b>.</li>
      <li>marks three states: <code>3D visible</code> / <code>3D visible*</code> (name-family match)/ <b>No independent model</b> (recorded in the damage model but no 3D geometry); supports "only show what 3D cannot see" filtering.</li>
      <li>Tested: AH-64E 21/42 visible, 21/42 without model; M1A2 SEP 356 visible / 254 without model.</li>
    </ul>
    <h5 class="cld-sub">6. Icon completion</h5>
    <ul>
      <li>Pylon library <b>899 / 905</b> Uses real icons (including "pylon within pylon" double-layer containers resolving down to the real ammunition icon).</li>
      <li>Ammunition catalog <b>2265 entries</b> all have icons; missing ones use a placeholder, eliminating blank cells.</li>
    </ul>
    <h5 class="cld-sub">7. Tank active protection system (APS)</h5>
    <ul>
      <li>Supports copying from Arena / Trophy donor <b>the entire set of</b> active protection system, and editing reaction time, loading, reloading, interceptor count, and each module's detection and detonation distances item by item.</li>
      <li>Note: the interceptor's launch position/appearance is limited by the target vehicle's 3D skeleton bones (the tool only changes data, not the model).</li>
    </ul>
    <h5 class="cld-sub">8. Aircraft electronic countermeasures (ECM / IRCM)</h5>
    <ul>
      <li>Inject ECM (radar jamming) or IRCM (infrared countermeasures) into any aircraft/helicopter, with kit selection and <b>item-by-item editing of kit internal parameters</b> (jamming angle/distance/bands/coverage sectors, etc.).</li>
      <li>Note: kit is a globally shared file; one change affects all vehicles using that kit.</li>
    </ul>
    <h5 class="cld-sub">9. Bomb-release speed-limit adjustment</h5>
    <ul>
      <li>Guided/rocket-assisted bombs' release Mach number and speed limit are adjustable; conventional iron bombs are not speed-limited and need no adjustment.</li>
    </ul>
    <h5>II. Optimizations and improvements</h5>
    <h5 class="cld-sub">1. Loading performance</h5>
    <p>The following are local measurements, for reference only; actual times vary by machine configuration and game data size.</p>
    <table>
      <thead><tr><th>Endpoint</th><th>Before</th><th>After</th></tr></thead>
      <tbody>
        <tr><td>Ammunition library (cold start)</td><td>30.2 s</td><td><b>8.2 s</b></td></tr>
        <tr><td>Ammunition library (after install)</td><td>30.2 s</td><td><b>0.29 s</b></td></tr>
        <tr><td>Ammunition library (second launch)</td><td>30.2 s</td><td><b>0.012 s</b></td></tr>
        <tr><td>Field options</td><td>36.7 s</td><td>8.6 s</td></tr>
        <tr><td>Pylon library</td><td>6.5 s</td><td>Cache hit &lt; 0.02 s</td></tr>
        <tr><td>Ammunition catalog</td><td>4.9 s</td><td>Cache hit &lt; 0.03 s</td></tr>
        <tr><td>Tech tree / material / weapon name</td><td>—</td><td>All &lt; 1 s</td></tr>
      </tbody>
    </table>
    <p>Implementation highlights:</p>
    <ul>
      <li>The bottleneck was identified as <b>pure-Python blk parsing</b> (29.0 s of 30.2 s), not I/O.</li>
      <li>Cold start now uses <b>multi-process parsing</b> (8 processes, parsing 29.0 s → 7.4 s); the thread pool was actually slower in testing and has been dropped.</li>
      <li>Added a disk cache layer that auto-invalidates and rebuilds by archive and code fingerprint, no manual cache clearing needed.</li>
      <li>Add <b>Member-level cache</b>: after install repack the container changes but the gun blk bytes are unchanged, so the whole segment is no longer re-parsed.</li>
      <li>The background classification thread yields during cache rebuild to avoid lock contention; icon responses use ETag + cache to reduce repeated downloads.</li>
      <li>Long tasks show "Syncing data... N%" progress, appearing only after &gt; 400 ms (no flash on cache hit).</li>
    </ul>
    <h5 class="cld-sub">2. 3D view interaction redesign</h5>
    <ul>
      <li>Filtering simplified from two parallel rows of "layer + part" to <b>a single "part" dimension</b> (hull / turret / gun mantlet / add-on armor / internal parts / other).</li>
      <li>"Layer" leaves filtering and only serves as a render legend (translucent / solid / darkened); cross-filtering is moved into collapsed advanced options.</li>
      <li><b>Filtering and highlighting fully separated</b>: single-click highlights, clicking the same block or blank space cancels, double-click highlights and zooms.</li>
      <li>Added real-time count "Showing N/M · K filtered out" and <b>one-click filter reset</b>.</li>
      <li><b>Complex armor aggregates and drills down by part</b>: the title shows the layer count, more than 8 layers collapsed by default; expanding indents to show each layer's thickness, mass, and material; simple vehicles auto-render as "part = one layer".</li>
      <li>Operation steps: viewing a part's armor 4 steps → <b>1 step</b>; canceling highlight "no entry" → <b>1 step</b>; resetting all filters up to 11 steps → <b>1 step</b>.</li>
    </ul>
    <h5 class="cld-sub">3. UI cleanup</h5>
    <ul>
      <li>Color scheme and hierarchy unified to semantic colors, with both light and dark themes adjusted together; primary (solid) and secondary (outline) actions are visually distinguished.</li>
      <li><b>Removed 4 duplicate entries</b>: nation selection, view switching, settings, and the top-right hint line; the settings entry is moved to the bottom of the left icon bar (the sole site-wide entry).</li>
      <li>The tech-tree empty state becomes guidance text instead of a large blank area.</li>
    </ul>
    <h5>III. Bug fixes</h5>
    <h5 class="cld-sub">Player feedback (5 items)</h5>
    <table>
      <thead><tr><th>Issue</th><th>Fix</th></tr></thead>
      <tbody>
        <tr><td>Every install prompts "integrity check not all green"</td><td>When the check script is absent or fails, auto-fall back to built-in SHA-256 verification (8 items, including language packs); failure prompt includes key lines</td></tr>
        <tr><td>517 aircraft have no edit UI</td><td>Fixed flight-model path resolution (the real cause was a mismatch between unit ID and model file name);<b>all 1546 aircraft can now be opened</b></td></tr>
        <tr><td>First launch prompts "game directory not found" and stalls</td><td>Continue auto-detection when the configured path is invalid; non-interactive environments no longer block waiting for input</td></tr>
        <tr><td>Service started but the browser did not open the page</td><td>Invoke directly in Chrome → Edge → Firefox order; on failure print the address and keep the window</td></tr>
        <tr><td>Two same-named vehicles in the list</td><td>Same-named entries are distinguished by appended unit ID</td></tr>
      </tbody>
    </table>
    <h5 class="cld-sub">Other fixes</h5>
    <table>
      <thead><tr><th>Issue</th><th>Fix</th></tr></thead>
      <tbody>
        <tr><td>Editing multiple fields in the ammunition editor only increments "N changed" by 1</td><td>Counting changed to per-field</td></tr>
        <tr><td>Some ammunition fields not editable in the UI</td><td>Added control-surface overload, second-stage power, and other fields so the UI matches the backend whitelist (21 items)</td></tr>
        <tr><td>Install button gray with no reason</td><td>Distinguish three states: "no pending changes / server busy / page self-check failed"</td></tr>
        <tr><td>Button can still be enabled after page self-check failure</td><td>Changed to hard lock</td></tr>
        <tr><td>Mount dialog classifies pods, torpedoes, and countermeasures as "bombs"</td><td>Classification logic rewritten, new independent categories added</td></tr>
        <tr><td>Countermeasures, some air-to-ground missiles, and anti-submarine depth charges misclassified</td><td>Corrected per category</td></tr>
        <tr><td>Top-left buttons of the 3D view display incompletely</td><td>Moved out of the canvas overlay into a standalone toolbar above the canvas</td></tr>
        <tr><td>Helicopter engine parameters located in the "Aerodynamics" page</td><td>Moved to the "Power" page</td></tr>
      </tbody>
    </table>
    <h5>IV. Upgrade notes</h5>
    <ul>
      <li><b>0.9.5+ users</b>: overwrite the package directly, and after the first launch re-run "Install" once as prompted.</li>
      <li><b>0.9.5 users</b>: may keep using v2.9.0; if a feature is abnormal after upgrade, roll back to v2.9.0.</li>
      <li>The first launch after upgrade rebuilds the cache, showing "Syncing data..." meanwhile.</li>
    </ul>
    <p class="sign">Author: Afdian-Anonymous · Support: ifdian.net/a/WarThunder_free_mod</p>
  `,
null,
null,
null,
null,
null,
null,
null,
];
