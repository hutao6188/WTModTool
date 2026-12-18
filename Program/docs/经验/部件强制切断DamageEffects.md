# 部件「受伤强制损坏」= DamageEffects 的 cut / 跨部件规则（2026-12-17 诊断）

> 触发：用户「有些地方，受到伤害会强制损坏，请让玩家可调节（比如直升机尾翼）」。
> 对象：F: 2.61（`F:\warrr\WarThunderOffline_0.9.5\WarThunderOffline\WarThunderOffline`）；对照 dev 2.63 同格式。
> 状态：**只读诊断 + 方案，未改代码/未写 F:**（等确认后实现）。探测脚本：`E:\DSH\team\work\wtmodtool\fix309\`。

## 1. 结论：不是 DamageParts 的 hp/armor，而是同层 `DamageEffects`
- unit blk 顶层有两个独立块：
  - `DamageParts { <材质组> { <部件> { hp / armorThickness / armorThrough / armorClass / genericDamageMult / ... } } }` —— 决定部件耐久、抗穿、减伤。工具已可改（`air_part`/`armor`）。
  - **`DamageEffects { part { name:t="<部件>"; onHit { damage:r=..; cut:r=..; <跨部件>_dm:r=..; ... } onKill { ... } } ... }`** —— **受击/击毁时的强制效果**。`cut`/跨部件值就是玩家感知的「一受伤就强制损坏/切断（断尾）」。
- 规则结构（实测 ah_64a/mi_24d/z_10/tiger_uht）：
  - 每条规则 = 触发条件 + 效果：`damage:r=` 伤害阈值（可无 = 任意命中/击毁即触发）、`damageType:t=`（generic/cumulative/explosion/shatter/fire…，可无）、效果字段 `cut:r=`（本部件切断）、`<部件>_dm:r=`（跨部件切断，如 `tail_dm:0.6`）、`flame/smoke/fire/leak/leak_oil/expl/fHitCritical/nothing/canCut/part/...`（视觉/其它，保留不改）。
  - `onHit`：受击时按 `damage` 阈值触发；`onKill`：部件被击毁时触发（常见无 `damage` 的跨部件条目 = 无条件）。
- 取值：`cut` 0..1；`1.0` = 完全切断（工具 `app/kinds/armor.py:247` 既有注释：`onKill cut=1 → 打掉消失`）；`0` = 不切；中间值（0.25/0.5/0.6/0.8…）社区多按「概率」解读（ah_64a tail：30 伤 25%、50 伤 50%、65 伤 100%），精确引擎语义（概率 vs 比例）以游戏内验证为准。跨部件 `<part>_dm` 同理 0..1。
- **hp 与 cut 相互独立**：提高 `hp` 只加部件自身耐久，不会阻止命中达到 `damage` 阈值后的 `cut`，也不会阻止别处命中/击毁的跨部件强制切断——这就是「改了 hp 还是被强制损坏」的原因。

## 2. 实测样例（F: 2.61，ah_64a / mi_24d / z_10 / tiger_uht 同一模板）
部件名（`wtlib` 中文分类：`^tail`→尾段、`^fin`→垂尾、`^tailcontrol`→尾翼操纵、`^fuse`→机身、`^elevator`→升降舵、`^propeller|^prop`→螺旋桨/旋翼）：
- `tail_dm`（尾段/尾梁）：`onHit` 30→`cut:0.25`、50→`cut:0.5`、65→`cut:1.0`；`onKill` `tailcontrol_dm:1.0`（尾段毁→尾翼操纵强制坏）+ `cut:1.0` @20/30/50/65；首条 `onHit` 为 `{flame:0.2, smoke:0.2}`（任意命中，无 cut）。
- `fin_dm`（垂尾）：`onHit` 30→`cut:0.6`、65→`cut:1.0`；`onKill` 10/31/50→`cut:1.0`；`tailcontrol_dm` 跨部件条目。
- `fuse_dm`（机身）：`onHit` 50→`tail_dm:0.6`、70→`tail_dm:0.8`、100→`tail_dm:1.0`；`onKill` 多条 `tail_dm:1.0`（含无 `damage` 一条 = 无条件）；**机身受击/被毁会强制切尾**。
- `mi_24d` 差异：`fuse_dm.onHit` 20→0.2、30→0.4、50→0.6、70→0.8、100→0.9、200→1.0（+ `spar*_dm:1.0`、`canCut:1`）→ 不同机型数值不同，必须数据驱动、按 unit 实际读。
- 2.63 dev 对照：ah_64a 的 `DamageEffects` 34 parts、各 part 规则数与 F: 2.61 **完全一致** → 结构稳定，不是 2.63 新字段。

## 3. 覆盖（全库扫描）
- 3886 个 unit blk 均有 `DamageEffects`；**119/119 目录直升机**都有 tail/fin/fuse cut 规则；air 1704 台中 1693 有 `cut`、1697 有跨部件规则、1598 有 tail/fin 相关；1192 台 `tail_dm` 自身 onHit 有 cut；1605 台有规则引用 `tail_dm`。
- tank 1405 / ship 775：有 `DamageEffects`，但**无 `cut`、无跨部件 `<part>_dm`**（其 `part` 规则是 `expl/fire/fHitCritical/part` 等模块/弹药损伤；`cn_ztz_99a` 例：`ammo_body_dm` onHit `{damageType:cumulative, expl:0.4, fire:0.5, damage:75, fHitCritical:1}`）→ 语义不同，本次不做。

## 4. 工具现状（为什么现在调不了）
- 已可改 `DamageParts`：`app/kinds/armor.py::air_part`（`hp/genericDamageMult/fireProtectionHp/armorThickness/armorClass`；`W.AIR_PART_FIELDS`）；入口：装甲页飞机内部件表（`air.js::airGroupsHtml/airSkinPartsHtml`，`data-ap`/`data-af`）与 3D 面板（`mesh.js::v3Panel`，`data-g/data-n/data-f` → `armor` kind）；`06-collect.js` 收集。
- `DamageEffects` **无读取/展示/编辑**：全库只有 `app/kinds/armor.py:247-248` 在新增爆反装甲时给新部件补 `onKill cut=1`；`wtlib.air_damage_groups`（5065）只读 DamageParts 字段；`readers/air.py:226`、`readers/tank.py:540`、`meshsrv.air_structure`（1255+）只取 DamageParts；`air.js`/`mesh.js` 无表单；`06-collect.js` 无收集；`schema.py` 无字段。

## 5. 拟方案（待确认后实现；不硬编码机型/部件）
- **读**：`W.damage_effects(tree)`（或 `air_damage_effects`）解析 `DamageEffects.part`（兼容 part 多块 / name 多值两形态）→ 每部件 `{name, onHit:[{damage,damageType,cut,targets:{<part>:v},others:{...}}], onKill:[...]}`；反向索引 `forcedBy[target]`（如 `tail_dm` ← `fuse_dm.onHit 50/70/100`、`fuse_dm.onKill`）。挂到 `readers/air.py` `armor.groups[].parts[]`（`/api/air`）与 `meshsrv` 3D `armor` dict；air/heli 显示。
- **写**：新 kind（如 `damage_effect`/`air_effect`，`app/kinds/armor.py`，groups `('armor',)`）：`{unit, part, mode:'onHit'|'onKill', index, op:'set'|'delete'|'add', damage?, cut?, targets?:{name:value}}`；只改指定字段/目标键，**保留其它字段原样**；校验（`damage` 0..1e6、`cut`/目标值 0..1、目标部件须在 `DamageParts` 或已有规则部件集合、`part` 须存在；`_set_float_checked`/schema）；`pkg.aces.put(rel, t)` 写 unit blk（用工具解析的实际 rel）；走 `/api/save` → pending → 保存并安装；`armor` 组联动；清 3D 缓存。
- **UI**：3D 内部件面板（`mesh.js::v3Panel`）+ 装甲页飞机内部件表（`air.js`）加折叠区「受击强制切断（DamageEffects）」：本部件规则表（onHit/onKill、damage 阈值、cut、跨部件目标、其它效果只读摘要、删除）；选 `tail_dm` 同时列出「其它部件命中会强制切本部件」（`fuse_dm→tail_dm` 等，可改阈值/值/删）；可选快捷「关闭本部件强制切断」（cut/目标值置 0 或删键，保留 hp/视觉）与「提高阈值」。中文说明 + 六语（data-zh/en/ja/ko/ru + 6 JSON）、`check_i18n --strict`；`check_web_surface` 若新增导出/全局需 `--generate` + review；`node --check`/`py_compile`。
- **安全范围**：`cut` 0..1（0=不切、1=完全切断）；`damage` 0..1e6（删规则=永不触发）；跨部件值 0..1；`damageType`/视觉字段不动；`onKill` 无 damage=无条件；`cut=0` 不等于部件无敌（hp 归零仍坏）；改 `cut` 会改变断尾/严重损伤判定（单机离线）；操作前安装链自带备份。
- **确认点**：① 是否就是 `cut`/跨部件（ah_64a 实测例）；② UI 位置（3D+装甲页 vs 独立弹窗）；③ 是否加一键关闭/提高阈值；④ 是否允许新增规则（MVP 建议只改/删现有）；⑤ tank/ship 不纳入；⑥ cut 概率/比例语义待游戏内核对。

## 6. 验收（实现时）
离线：读 `ah_64a/mi_24d/z_10` 规则与原始树一致；kind 单测（临时目录/单测写回）；`node --check`、`py_compile`、`check_i18n --strict`、`check_web_surface` 基线 20 不增；live：3D/装甲页显示 tail/fin/fuse 规则；改 `tail_dm.onHit` 65→999/cut→0、删 `fuse_dm.onHit` 的 `tail_dm` 键 → pending 正确 → 保存并安装 → 重读一致；还原测试；备份 `work/_backup_fixNNN-*`；游戏关闭检查。

## 7. Stage 1（只读展示）已落地（fix309，2026-12-17；**写入/快捷操作待核对后再开**）

> 用户确认机制后先做只读：`tail_dm` 规则给 lead/用户核对；核对通过再做 `damage_effect` kind + 快捷操作。

- **wtlib.py `damage_effects(tree)`**：解析 `DamageEffects` → `{"parts": {name: {"onHit": [规则…], "onKill": […]}}, "order": [...], "forcedBy": {target: [{part, mode, index, value, damage, damageType, cut}]}, "count": n}`；规则 = `{damage?, damageType?, cut?, targets:{<part>:v}, others:{…}}`（跨部件 key 判定：`*_dm` 且数值；`others` 保留 flame/smoke/nothing/...）。只读、不改树；兼容 `part` 多块 / `name` 多值两形态。
- **readers/air.py**：`armor.groups[].parts[]` 每部件加 `effects` / `forcedBy`；`armor.damageEffects={count,partCount}`。
- **readers/tank.py**：air/heli 的 `parts[]` 加 `effects` / `forcedBy`；页面顶层加 `damageEffects` 摘要；tank/ship 不加（`None`）。
- **meshsrv.py**：`_decorate` 的 `s.armor` 加 `effects`/`forcedBy`；`air_structure` 的 `pinfo[*].armor` 同（结构件；结构件也挂上：engine*/transmission* 等）。
- **air.js**：`renderAirArmor` 新增卡片 `#airDmgFxCard`「受击强制切断（DamageEffects）」，`<details class="fold">`（摘要：`{t1} 个部件 / {t2} 条`）→ `damageEffectsAllHtml` 按部件列：本部件规则表（阶段/阈值 damage/切断 cut/跨部件目标/其它效果）+ 「其它部件命中会强制切本部件」（来源部件/阶段/阈值/`目标=值`）。只读，无输入框。
- **mesh.js**：`v3Panel` 选中部件（`s.armor.effects/forcedBy`）显示同样只读折叠块（`deFxBoxHtml`；engine 分支与 armor 分支都有）。helper 嵌套在 `renderAirArmor`/`v3Panel` 内（不新增顶层/导出名，`check_web_surface` 保持基线 20）。
- **i18n**：`ui.text.11113..11127`（六语 `data-*.js` + `<lang>.json`，`check_i18n --strict` 通过）。
- **测试**：`fix309/t_read.py`（wtlib：ah_64a/mi_24d/z_10/tiger_uht，tail_dm 30/50/65→.25/.5/1.0；fuse_dm forcedBy 50/70/100；mi_24d 20/30/50/70/100/200）；`fix309/live_read.py`（重启后 `/api/air`、`/api/tank`、`/api/mesh` 均带 effects/forcedBy；非 air 无；ready/pending=0）**ALL PASS**；`node --check`（air/mesh）、`py_compile`、`check_i18n --strict`、`check_web_surface`=20（不增）。
- 装机：18 文件同步安装版（hash 一致）；tool 重启 ready。
- **下一步（Stage 2，待核对）**：`damage_effect` kind（`app/kinds/armor.py`，`set/delete/add` + `silence_part`/`raise_part` 快捷）、UI 可编辑输入（`data-de-*` + `06-collect.js` 收集）、快捷按钮（关闭本部件强制切断 / 提高阈值 ×3）、保存/刷新/联动、离线+装机验证。



## 8. Stage 2 已落地（fix334，2026-12-19）：可编辑

- **kind `damage_effect`**（`app/kinds/armor.py`，groups=('armor',)，needs=('pkg','unit')）→ 写逻辑在
  `wtlib.damage_effect_edit(tree, ch)`；`/api/save` → pending → 「保存并安装到游戏」落盘。
  payload：`{unit, part, op, mode?, index?, damage?, cut?, targets?, target?, factor?}`
  - `set`：改一条规则的 `damage`（0..1e6）/ `cut`（0..1）/ `targets`（`{<部件>_dm: 0..1}`；值 null=删该目标键）
  - `delete`：删一条规则（删空则该阶段键移除）；`delete_target`：删某目标键
  - `add`：给 (part, mode) 追加一条新规则（至少 damage/cut/targets 之一；damage 省略=无条件）
  - `silence`：关闭本部件强制切断 —— 本部件规则 `cut`→0、本部件规则的目标值→0、其它部件规则里指向本部件的目标值→0
    （不动 hp / 视觉 / 阈值 / 其它字段）；返回 cutZeroed / ownTargetsZeroed / incomingZeroed
  - `raise`：阈值 ×factor（默认 3，1..100）—— 本部件规则 + 指向本部件的规则里的 `damage`；无 damage 的无条件规则不动
    （返回 raised / unconditional）
  - 校验：part 必须存在；mode ∈ onHit/onKill；index 必须命中；目标键须 `_dm` 结尾且存在于 DamageEffects/DamageParts；
    越界/非数硬拒（错误进 results[].error，数据不变）。
  - 只改指定字段/目标键：`others`（flame/smoke/leak/fire/expl/fHitCritical/nothing/canCut…）与 `damageType` 原样保留；
    hp 仍归 `air_part`（DamageParts），与 cut 独立。
- **前端**：`web/js/shared/damage-effects.js`（新共享组件，经 `window.__WTSHARED.damageEffects` 暴露，`main.js` 挂载）：
  `deFxEditorHtml(...)` + `bindDamageEffects(onDone)`；装甲页 `air.js`（`#airDmgFxCard` 折叠区）与 3D 面板 `mesh.js`
  （`v3Panel` 的 `deFxBoxHtml`）共用；输入框 `data-de / data-de-f / data-de-t`、删除 `data-de-del / data-de-delt`、
  快捷 `data-de-act=silence|raise`；`legacy/06-collect.js` 收集 `input[data-de]` → `damage_effect` set（跨部件目标留空 = null 删键）。
  快捷/删除按钮立即 POST `/api/save`，成功后 toast 并重新拉 `/api/air` 或 `/api/mesh` 重画（进待改动，仍需点「保存并安装到游戏」）。
- **i18n**：`ui.text.11114` 文案改为可编辑口径；新增 `11128..11142`（六语 js+json 同步；`check_i18n --strict` 过）。
- **静态**：`node --check`（新共享模块 / main.js / air.js / mesh.js / 06-collect.js）通过；`py_compile` 通过；
  `check_web_surface --generate` 后 11 项 FAIL 均为既有漂移（03 预算 / 导出声明 / tech→weight / economy→shared 等，未新增）；
  `selftest_schema` 全绿（kind 28/103）；`check_arch` 仍 21 条既有违规（未新增）。
- **验证**：
  - `fix334/t_backend.py` 28 项（wtlib 纯函数：set/targets/delete/delete_target/add/silence/raise/错误校验/保留其它字段）；
  - `fix334/e2e_http.py` 31 项（沙箱 8851：/api/air 读回、/api/mesh 带 effects/forcedBy、set→readback、targets null 删键、
    silence/raise/add/delete、错误拒绝且数据不变、坦克单位拒绝、pending 记录）；
  - `fix334/cdp_ui_test.py` 17 项（Edge headless + CDP 真实页面：打开 ah_64a→装甲页→编辑器有 320 个 data-de 输入 /
    68 快捷按钮 / 128 删除按钮；改输入后 `collectChanges()` 产出两条 damage_effect set；点击「关闭本部件强制切断」→
    toast「cut 7 处、本部件目标 2 处、其它部件指向它 12 处 → 0」→ 页面重画 cut=0 / 目标=0 → 服务端同步；
    视觉 flame 保留、damage 未被 silence 改动；`data-de-delt` 点击 + uiConfirm 删除 tailcontrol_dm 成功）；
  - 3D 面板：读到 `#v3d-panel` 的 `input[data-de]` 38 个 / 快捷 4 / 删除 12（选 fuse_dm 时）→ 同一组件已生效；
  - 安装版 8850：22 文件同步（hash 一致，备份 `fix334/backup-installed/`）→ 重启 ready 3.9.7 → 只读浏览器验证
    `window.__WTSHARED.damageEffects` 存在、ah_64a 装甲页 320 输入 / 68 快捷 / 128 删除、tail_dm onHit#3 damage=65 cut=1、
    错误条空、pending 仍 0。
- **不适用**：坦克/舰船的 DamageEffects 是模块损坏语义（无 cut / 跨部件 *_dm），仍只读不展示、kind 对它们会报「没有部件」；
  仅单机离线（改 cut 会改断尾/严重损伤判定）。
