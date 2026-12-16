# 载具 UI 图片与资料卡文字（2026-12-13）

> 来源：载具制作者报告《资料卡 / 科技树图片资源更新说明》（WOP 离线版 2.61.0.11 / 0.9.5+）。
> 本文按报告原样整理，并补充与工具已实现机制的区分（见 §四）。

## 一、三种 UI 图片

| 用途 | 虚拟路径（游戏内） | 容器 / 成员 | 格式与尺寸 |
|---|---|---|---|
| 科技树卡片图 / 资料卡大图 | `ui/tanks/<unit>.avif` | `client/ui/tex.vromfs.bin` → `tanks/<unit>.avif` | **AVIF，512×256（2:1，带透明）** |
| 车辆资料卡 / 编组小图标 | `ui/units/<unit>.ddsx` | `client/ui/atlases.vromfs.bin` → `units/<unit>.ddsx` | **DDSX（WT 自有容器，DXT5），76×68** |
| HUD / 击杀信息 / 列表小图标 | `ui/gameuiskin/<unit>_ico.svg` | `client/ui/atlases.vromfs.bin` → `gameuiskin/<unit>_ico.svg` | **SVG，40×40 viewBox** |

- `ui/tanks/*.avif` 同时用于**科技树卡片**和**资料卡大图**；
- `ui/units/*.ddsx` 用于资料卡 / 编组 / 列表小图标；
- `ui/gameuiskin/*_ico.svg` 用于 HUD / 击杀信息 / 计分板（40×40）。

## 二、命名与格式细节

### 命名
- 文件名 = **unit id**（如 `ztz100`、`cn_ztz_99a`、`mod_xxx_yyy`），**大小写、下划线必须完全一致**；
- 三个文件分别：`ui/tanks/<unit>.avif`、`ui/units/<unit>.ddsx`、`ui/gameuiskin/<unit>_ico.svg`。

### 规格（参考原版）
| 类型 | 格式 | 参考 |
|---|---|---|
| 科技树/资料卡大图 | AVIF 512×256 透明 | 原版 `cn_ztz_99a.avif` = 28,274 B |
| 单位小图标 | WT DDSX（头 `DDSx` = `44 44 53 78` + `DXT5`），76×68 | 原版 `cn_ztz_99a.ddsx` = 2,120 B |
| HUD 图标 | SVG 40×40 viewBox | 原版 `cn_ztz_99a_ico.svg` = 8,789 B，`viewBox="0 0 39.969 40"` |

### 制作建议
- **AVIF**：PS/Krita 导出 512×256 PNG（透明）→ `avifenc` / ImageMagick / Pillow `save(..., format='AVIF')`。
- **DDSX**：不要直接放 `.dds`。复制同尺寸原版 `.ddsx` 模板只替换像素数据，或用社区 WT 图标工具；保持 76×68、DXT5、相同 mip。
- **SVG**：任意矢量编辑器，画布 40×40，导出 SVG 1.1。
- **颜色**：AVIF/DDSX 需透明 alpha，SVG 透明画布；不要纯黑底（会显示黑块）。

## 三、落盘位置与容器

### 方式 A：loose 覆盖（推荐，最简单）
```
client/ui/tanks/<unit>.avif
client/ui/units/<unit>.ddsx
client/ui/gameuiskin/<unit>_ico.svg
```
引擎优先读 loose 文件覆盖 vromfs 同名虚拟路径；2.61.0.11 实测 `ui/tanks`、`ui/units` 有效（`ui/gameuiskin` 同理，个别版本不生效再用方式 B）。

### 方式 B：改容器（发布源码/整合包）
- `client/ui/tex.vromfs.bin`：加入/替换成员 `tanks/<unit>.avif`
- `client/ui/atlases.vromfs.bin`：加入/替换 `units/<unit>.ddsx` 与 `gameuiskin/<unit>_ico.svg`
- 打包时必须保留文件末尾 **256 字节 trailer**，否则引擎/启动器校验报错；不要改其它成员。
- 项目内用 `work/vromfs-tool` 的 `VromfsFile.pack_into(...)`。

### 门禁 / 哈希
- 启动器**硬校验**只有 `aces / char / gui / game / lang` 的 SHA256；`ui/tex.vromfs.bin`、`ui/atlases.vromfs.bin` **不在** `data/client-build.json` 硬校验内，改这两个一般不用动 `client-build.json`。
- 走 **WtSynth 0.9.5+ 的 13249 文件 SHA-256 清单**时：新增 loose UI 文件不在清单里 → 不影响；直接改容器成员会让容器哈希偏离清单 → 需同步清单或改用 loose 覆盖。
- 改 `char` 要更 `charSHA256`；改 `lang` 更 `langSHA256`；改 `gui` 更 `guiSHA256`。

## 四、资料卡附加文字

### 4.1 显示逻辑（`client/gui.vromfs.bin` → `scripts/airinfo.nut` 约 1301-1323 行）
```nut
let addInfoTextsList = []
...
let exclusiveText = unit.name == "mod_zbd100_zbd100"
  ? "「独占载具 : 无风の涟制作」"
  : unit.getOfflineExclusiveText()
if (exclusiveText != "")
  addInfoTextsList.append(colorize("chapterUnlockedColor", exclusiveText))
else if (unit.event) {
  let eventLangBlk = GUI.get()?.eventLang
  let eventLang = eventLangBlk?[unit.event]
    ? "".join(getLocIdsArray(eventLangBlk?[unit.event]).map(@(id) loc(id)))
    : loc($"event/{unit.event}")
  addInfoTextsList.append(colorize("chapterUnlockedColor",
    loc($"mainmenu/eventVehicle", { event = eventLang })))
}
```
**优先级：独占文字 `exclusiveText` 优先；没有才显示活动载具 `event`。**

### 4.2 活动载具（QN506 机制）
| 位置 | 内容 |
|---|---|
| `char.vromfs.bin → config/wpcost.blk → cn_qn506` | `event:t="craft_2023_spring"`（另有 `gift:t="msi_notebook"`） |
| `lang.vromfs.bin → lang/menu.csv` | `"mainmenu/eventVehicle";"Event vehicle: {event}";…;"活动载具：{event}";…` |
| `lang.vromfs.bin → lang/menu.csv` | `"event/<eventId>";…`（事件名；或 `GUI.get().eventLang` 映射） |

新增/自定义：
1. wpcost 对应单位块加 `event:t="<你的事件id>"`；
2. `lang/menu.csv` 加 `"event/<id>";"…";…;"中文名";…`；
3. 有专门 `eventLang` 映射可加，否则回退 `loc("event/<id>")`；
4. 改 char 更新 `charSHA256`，改 lang 更新 `langSHA256`。

### 4.3 独占载具（ZBD100 机制）
**路径 A：WOP Mod 注册表（推荐给 Mod 载具）**
- `Mod/<模组id>/vehicles.json` 条目写：
  ```json
  "exclusiveText": "「独占载具 : 作者名」"
  ```
- WOP 启动器写入 `work/mod-runtime/registry.json` 的 `units.<unitId>.exclusiveText`；
- 客户端脚本链：`gui.vromfs.bin → scripts/offline/modregistry.nut` → `scripts/unit/unit.nut::getOfflineExclusiveText()` → `airinfo.nut` 显示；
- **Mod 载具只要 `exclusiveText` 非空即显示，不必改 GUI 脚本。**

**路径 B：原生载具 / 固定文字（改 GUI）**
- 解包 `gui.vromfs.bin`，改 `scripts/airinfo.nut` 分支（按 unit id）；
- 重打包保留末尾 256 字节 trailer，更新 `data/client-build.json → guiSHA256`（硬校验，否则 Exit 1）。

### 4.4 选择建议
| 想显示 | 原生载具（char） | Mod 载具 |
|---|---|---|
| 活动载具：活动名 | wpcost `event` + `lang/menu.csv` `event/<id>` | 同左（mod 最终仍是 wpcost） |
| 独占载具：作者/说明 | 改 `gui.vromfs.bin → scripts/airinfo.nut` | `vehicles.json → exclusiveText`（推荐）；或改 GUI |
| 任意固定文字 | 改 `airinfo.nut` 拼字符串 | `exclusiveText`（≤120 字单行） |

### 4.5 哈希同步表
| 改动 | 文件 | 更新 |
|---|---|---|
| `event`/`gift` | `char.vromfs.bin → config/wpcost.blk` | `charSHA256` |
| 事件名本地化 | `lang.vromfs.bin → lang/menu.csv` | `langSHA256` |
| 独占文字（原生） | `gui.vromfs.bin → scripts/airinfo.nut` | `guiSHA256` |
| 独占文字（Mod） | `Mod/<id>/vehicles.json → exclusiveText` | 无需 client-build（启动器重建 registry） |

### 4.6 实例
- **QN506**：`wpcost.blk → cn_qn506{ event:t="craft_2023_spring" }` → 显示“活动载具：<事件名>”。
- **ZBD100**：`gui.vromfs.bin → scripts/airinfo.nut` 里 `unit.name == "mod_zbd100_zbd100"` 分支 → “「独占载具 : 无风の涟制作」”。

## 五、常见问题
| 症状 | 原因 |
|---|---|
| 科技树卡片空白/白块 | 缺 `ui/tanks/<unit>.avif`，或尺寸/格式不对（必须 512×256 AVIF） |
| 资料卡图片空白 | 先查 `ui/tanks/<unit>.avif`；小图标查 `ui/units/<unit>.ddsx` |
| HUD/击杀/计分板无图标 | 缺 `ui/gameuiskin/<unit>_ico.svg`；日志报 `File not found: 'ui/gameuiskin/<unit>_ico.svg'` |
| 只放 loose 可以吗 | 可以，`client/ui/...` loose 覆盖 2.61.0.11 实测有效；发布整合包建议 loose 与容器二选一 |
| 要改 client-build.json 吗 | 只加/改 `ui/` 图片不需要；改 `gui.vromfs.bin` 才需 `guiSHA256`。注意 `ui/gameuiskin` 虚拟路径在 `atlases.vromfs.bin`，不是 `gui.vromfs.bin` |

## 六、两种 Mod 机制必须区分（本工具相关）

本项目/游戏里存在**两套不同的 Mod 机制**，加载方式、目录、写入路径都不同，不要混用：

### 6.1 WOP `Mod/<id>/` + `vehicles.json`（WOP 启动器注册表机制）
- 目录：`<游戏根>/Mod/<mod-id>/`，含 `mod.json`、`vehicles.json`、`native/*.blk`；
- `vehicles.json` 字段：`id`（如 `mod_wt_newvehicles_f_35a`）、`base`、`rank`、`battleRating`、`nativeFile`、`economySource`、`techTreeFolderWith`、`country`、`exclusiveText` 等；
- 加载：WOP 启动器把 `vehicles.json` 写入 `work/mod-runtime/registry.json`，客户端 `modregistry.nut` 读取；载具用 `nativeFile` 增量加载；
- 资料卡文字：`exclusiveText` 走 registry（推荐），无需改 GUI；
- 写入：改 `Mod/<id>/vehicles.json` / `native/*.blk`（明文）。
- 工具现状：**未实现这套机制的扫描**（fix201 曾误以为它就是 MOD 格式，后修正）。

### 6.2 `client/content/pkg_local/`（本地内容包，工具 P1/P2 实现）
- 目录：`<游戏根>/client/content/pkg_local/`（**不是** `Mod/`；无 `mod.json`/`vehicles.json`）；
- 载具：`gameData/units/tankModels/<unit>.blk`（id = 文件名）、`gameData/weapons/...`、`gameData/weaponPresets/...`、资源 `res/pkg_local_/*.grp`；
- 加载：WT 本地包，启动自动加载，与基础 vromfs 同构（同路径覆盖基础、新路径增量）；
- 资料卡文字：需要 wpcost `event` 或 GUI `exclusiveText`（**pkg_local 没有 vehicles.json 的 exclusiveText 捷径**）；
- 写入：直接改明文 `.blk`（工具 `LocalAces` 门面 + `blkemit` 文本序列化 + `work/_mod_backups` 备份），不需要 vromfs 打包/「保存并安装」，重启游戏生效。

> 本工具 P1/P2（fix201–fix209）做的是 **6.2 pkg_local**：扫描 `<game>/client/content/pkg_local/gameData/**/*.blk` → units（`mod:true`、MOD 徽标）→ 可编辑并写回明文 blk。
> 6.1 的 `Mod/<id>+vehicles.json`（WOP 启动器注册表）是另一套，当前只作为资料卡文字机制记录，尚未接入扫描/编辑。

## 补记（2026-12-16 复核）
- 原始报告已存 `E:\DSH\team\work\wtmodtool\refs\载具制作者-资料卡与科技树图片更新报告.md`；本文与 KB §57 已覆盖其全部要点（含 FAQ：缺图症状/loose 有效/WtSynth 清单/trailer/透明 alpha）。
- 复核修正：`载具植入机制.md` 的单位图标路径 `ui/unitskin/<unit>.ddsx` → **`ui/units/<unit>.ddsx`**（本机 `client/ui/atlases.vromfs.bin` 实测成员 `units/cn_ztz_99a.ddsx`、`gameuiskin/cn_ztz_99a_ico.svg`；`tex.vromfs.bin` 为 `tanks/cn_ztz_99a.avif`，无 `unitskin/`）。
- 工具现状（2026-12-16）：跨国复制会拷三种 loose UI 图（`crossnation.py::_copy_ui_images`）；`crossmods.py` 已写入/迁移 Mod `vehicles.json` 的 `exclusiveText`；**尚未接入**：新载具/Mod 车一键加/换 UI 图、原生 `airinfo.nut` 独占文字、wpcost `event` + `lang/menu.csv` `event/<id>` 的资料卡文字编辑器。
- F: 当前 `ztz100` 的 `client/ui/tanks/ztz100.avif`、`client/ui/units/ztz100.ddsx`、`client/ui/gameuiskin/ztz100_ico.svg` 三张 loose 均不存在（12-11 报告时前两张还在 → 可能被清理/重装/换存档目录；做 ZTZ100 时记得补 `_ico.svg` 等三图）。

## 已实装（fix299，2026-12-16）：工具里的资料卡图/文字一键化
- **入口**：载具「总览」页「资源」卡右上 **改图 / 改文字…** → `unitCardDialog(unit)`（`web/js/pages/overview.js`）；unit id 默认当前车，可手填 Mod/新载具 id。
- **资料卡图（主目标）**：`ui/tanks/<unit>.avif`（512×256 AVIF，资料卡/科技树卡片大图）——标题写明「资料卡图（资料卡 / 科技树卡片大图）」+「★ 改图主目标」；另两栏明确「载具小图标 ui/units/<unit>.ddsx（不是资料卡大图）」与「HUD / 击杀图标 ui/gameuiskin/<unit>_ico.svg（40×40 SVG）」。
- **AVIF**：工具**不内置编码**（本机无 Pillow/avifenc/magick/ffmpeg）→ 只收现成 AVIF（上传 / 从模板车复制）；严格校验 `ftyp avif` + `ispe` = **512×256**（tex 里 1273/1273 张 tanks avif 全 512×256）；PNG/JPG 直接提示先转 AVIF（PS/Krita→avifenc/Pillow/在线工具）。
- **DDSX 放宽**：4095 个 units ddsx 全 `DDSx`+`DXT5`、高恒 68、宽 68–112（76×68 只是其中 343 个；Maus=72×68）→ 校验 `DDSx`+`DXT5`+高 68+宽 64–128（UI 写"常用 76×68，按原图宽高"）；标准 `.dds`/PNG/DXT1/高≠68 拒绝并给中文原因。**SVG**：`<svg>`+viewBox≈40×40（±1）+ 禁脚本/实体 + ≤512KB。
- **落盘**：`client/ui/...` loose（文件名严格=unit id、大小写保留；写前备份旧 loose `work/_backup_unit_ui/<ts>/<rel>`；`remove` 删 loose 回容器默认）；**立即生效不用保存并安装**。`/api/assets`、`/api/unitimg`、`/api/icon` 均 loose 优先（换图后工具预览立刻更新）。
- **资料卡文字**：活动载具 = wpcost `event = wttool_event_<unit>` + `lang/menu.csv` `event/<id>` 行（24 列，六语同值，其余语列同值；清空只删 wpcost event、lang 旧行保留）→ 走「保存并安装」；独占载具 = `Mod/*/vehicles.json` 条目 `exclusiveText`（按 id/displayName/nativeFile 主干匹配；备份 `work/_backup_mod_vehicles/`；跨国副本同时写 `Program/_cross_nation.json` 台账 `exclusiveText`）→ **重启游戏**（WOP 启动器重建 registry）生效；原生车无 Mod 条目 → 提示需改 `gui/scripts/airinfo.nut`（本工具不改）。
- **代码**：`app/kinds/unitcard.py`（`unit_ui_image` / `unit_card_text`）；`assets_page` 扩展只读字段（宽高/eventName/modEntry）；`agent` 测试 `fix298/t_all299.py`、`t_js299.mjs`；KB §93.3。

## 补记（fix302，2026-12-16 晚）：Mod 车资料卡大图为什么空白（全库 47 台）

**现象**：用户截图「铠甲 SM-SV」（`mod_wt_cross_nation_ussr_pantsyr_sm_sv_germany`）资料卡（stat card）大图**整块空白**。核查发现不是这一台：**F: 全部 47 个 WOP Mod 单位（`mod_*`）资料卡大图都没图**（用户只是先看到铠甲）。

**根因（客户端两条路径，别混）**：
- 资料卡大图 = `gui/scripts/unit/unitinfotexts.nut::getUnitTooltipImage(unit)`（`airinfo.nut` 的 `aircraft-image` 用它）：
  - 特判：`mod_zbd100_zbd100` → `!ui/images/offline/zbd100_tooltip.png`；`mod_m1agds_m1agds`（`AGDS_UNIT`）→ `!ui/images/offline/m1agds_tooltip.png`；`unit.customTooltipImage`；原生 `germ_sub_type_7`（无大 AVIF）→ `image_for_air(unit)`；
  - 其余一律 `!ui/{tanks|aircrafts|ships}/{unit.name}.avif`（**按自身 unit id**）。
- WOP `gui/scripts/offline/modregistry.nut`（`get_wpcost_blk`）：`exclusiveText` 为空 → `target.customImage = entry.modBase`；非空 → `target.removeParam("customImage")`。`customImage` 只影响 `image_for_air`/`get_unit_icon_by_unit`（小图标/列表图），**不改变资料卡大图路径**。
- 所以 Mod 车（`mod_*`）一直缺自己的 `ui/<kinddir>/<mod_*>.avif` → 资料卡大图空白；有 `exclusiveText` 的 3 台（`mod_m1agds_m1agds`、`mod_wt_cross_nation_ussr_pantsyr_sm_sv_germany`、`mod_wt_cross_nation_j_11_china`）连小图标/HUD 图标也缺（`customImage` 被删）。
- 另外：`zbd100`/`m1agds` 的离线兜底图 `client/ui/images/offline/{zbd100,m1agds}_{tooltip,slot}.png`、`m1agds_group.png`、`{m1agds,zbd100}_ico.svg` 在 F: 也不存在（`client/ui` loose 曾被清理；容器 `images.vromfs.bin`/`gui` 里都没有）→ 这两台也空白。
- `mod_wt_newvehicles_germ_sub_type_21`（XXI 型潜艇）：母体 `germ_sub_type_7` 原生就没有大 AVIF（游戏特判走小图 `image_for_air`），Mod 克隆名不命中特判 → 仍无大图。
- `mod_wt_newvehicles_germ_leopard_1a3`：`modBase=germ_leopard_I`（大写 I），而图名是全小写 `tanks/germ_leopard_i.avif` → 必须**大小写不敏感**匹配。
- 旧 `app/kinds/crossnation.py::_copy_ui_images` 只被老「char/shop 跨国」调用；WOP Mod 系统跨国（`Mod/wt_cross_nation/vehicles.json`，`crossmods.py`/`crossmods2.py`）**从没拷过 UI 图**；且旧实现把大图固定写 `tanks/`（飞机/舰船错目录）。

**修法**：
- 新 `app/kinds/modui.py`（kind `mod_ui_sync`，已登记 `app/kinds/__init__.py`）：
  - `copy_unit_ui_images(new_id, base, kind=...)`：从 base 三张图（loose 优先→tex/atlases 容器；**大小写不敏感**）拷给 new_id：`client/ui/{tanks|aircrafts|ships}/<id>.avif`（kind 目录）、`client/ui/units/<id>.ddsx`、`client/ui/gameuiskin/<id>_ico.svg`；写前校验（AVIF 512×256 / DDSX / SVG；母体 80×40 的 HUD 图标直拷不套 40×40 上传校验）、备份旧 loose 到 `work/_backup_unit_ui/<ts>/`；own 已有则跳过；base 缺图 warning。
  - `sync_mod_ui_images(store=None, game_root=None, write_root=None, unit_ids=None)`：读 `work/mod-runtime/registry.json`，给所有 Mod 车补齐（幂等）；`remove_unit_ui_images(uid)` 删 loose（先备份）。
  - `mod_ui_sync` kind：`POST /api/save {changes:[{kind:'mod_ui_sync'}]}` 全库补齐（可 `units:[...]`）；~0.5s。
- **WOP Mod 系统跨国** `crossmods2.py`：`_cross_mod_add`（普通/隐藏）、`_cross_mod_add_hidden`、`_cross_mod_duplicate` 保存后调 `_cross_mod_sync_ui([ids])`；`_cross_mod_remove` 调 `_cross_mod_remove_ui([vid])`（`crossmods.py` 新增两个方法）→ 以后新建跨国/复制车自动带三张图。
- `crossnation.py::_copy_ui_images`/`_remove_ui_images` 改为委托 `modui`（按 kind 目录 + 大小写不敏感）。
- **改图/资源页按 kind 目录**：`app/kinds/unitcard.py`（`_rel_for`/`_unit_kind`：avif → `tanks|aircrafts|ships/<id>.avif`；`unit_ui_image` 写/读/删/模板复制都按 kind）；`app/store/readers/tank.py::assets_page` 返回 `imageDir` 并按 kind 读大图；`web/js/pages/overview.js` 资源卡与 `unitCardDialog` 路径用 `imageDir` 显示。→ 现在给飞机/舰船 Mod 车「改图」会写到正确目录（不再只写 tanks/）。
- **F: 数据**：
  - `sync_mod_ui_images` → 47 台共写 **140 张 loose**（45 own AVIF 512×256 + 47 units DDSX + 47 HUD SVG；XXI 潜艇母体无 AVIF → 缺 avif 1 张）；`germ_leopard_I` 大小写不敏感命中。
  - `client/ui/images/offline/` 补 7 张（AGDS/ZBD100）：`m1agds_tooltip.png`/`m1agds_group.png`（512×256）、`m1agds_slot.png`（128×128）← base `us_adats_bradley.avif` 用 Pillow(DSH 自带 python 12.3，AVIF 读 + PNG 写) 转；`zbd100_tooltip.png`（512×256）/`zbd100_slot.png`（128×128）← base `cn_vt_5.avif`；`m1agds_ico.svg`/`zbd100_ico.svg` ← base 车 HUD `gameuiskin/{us_adats_bradley,cn_vt_5}_ico.svg`。**是占位图**（用 base 车原图/图标；F: 上 WOP 原版 `m1agds_*`/`zbd100_*` 离线图已丢，`images.vromfs.bin`/`gui`/`work`/refs 全查无）——与 `customImage=modBase` 本来会显示的 base 图一致；要换正图可覆盖这 7 个 loose 文件。
  - 备份：`work/_backup_fix302-20261216-235255/`（`before_state.json` 改前 loose 清单、`sync_result.json`、`images_offline_before/`（若原有））；live「改图」测试的旧 loose 备份在 `work/_backup_unit_ui/<ts>/`。**不改容器/不改 `client-build.json`**（ui loose 不在硬校验；重启游戏生效）。
- **验证**（`E:\DSH\team\work\wtmodtool\fix302\`）：
  - `t_ui302.py`（离线，临时 write_root）ALL PASS：copy air→`aircrafts/`、`germ_leopard_I` 大小写不敏感、潜艇缺 AVIF 仅 warning、sync 3 台 8 张/幂等、remove 删+备份、`unitcard._rel_for/_unit_kind`、`crossmods2` 挂钩 4+1 处。
  - `verify_ui302.py`（F:）ALL PASS：47 台资料卡大图覆盖（45 own AVIF 有效 + AGDS/ZBD100 离线 PNG；仅 XXI 无）；小图标 47 台（45 DDSX 有效 + AGDS/ZBD100 slot PNG）；HUD 47 台 SVG；离线 7 张尺寸/PNG/SVG 合法；铠甲==`ussr_pantsyr_sm_sv` 原图字节、歼-11==`j_11` 原图字节、leopard/J-35/AGDS/ZBD100 已补；XXI 仅缺 avif。
  - `live_ui302.py` ALL PASS：`/api/assets` 铠甲 `imageDir=tanks avif found(loose)`、歼-11/J-35 `aircrafts found`、XXI `ships not found`、AGDS/ZTZ100 `tanks found`；`POST mod_ui_sync` → `units=47 copied=0 skipped=140 warnings=1`（幂等）；`unit_ui_image` 模板复制：歼-11 from j_11 → `client/ui/aircrafts/mod_wt_cross_nation_j_11_china.avif`（512×256）；铠甲 from `ussr_pantsyr_sm_sv` → `client/ui/tanks/...avif`。
  - `py_compile` / `node --check overview.js` 过；`check_i18n --strict` 全过；`check_web_surface` 仍 20 项既有失败（无新增）。
- **已知/边界**：① XXI 型潜艇（`mod_wt_newvehicles_germ_sub_type_21`）大图仍空（母体 Type VII 原生无大 AVIF；现可用「改图」上传/从其它单位复制 AVIF → 写 `ships/`）；② `m1agds`/`zbd100` 的离线图是 base 占位，非专属美术；③ `client/ui` loose 若再被清理/WOP 重装，重跑 `POST /api/save {changes:[{kind:'mod_ui_sync'}]}`（离线 png 不会自动重建，需再补 `images/offline/`）；④ 非 Mod 原生车缺图不属本次（原生图都在 tex/atlases 容器里）。

