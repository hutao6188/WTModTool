# PzH 155mm M107 HE 恢复与基线污染

> 一句话结论：PzH 2000 的 `155mm_l52_user_cannon.blk` 相对原始基线被改出 **13 处漂移**（交接文档只记 5 处）；恢复必须以 `work/backups/aces-original.vromfs.bin` 为唯一干净源（`data/client-base` 的 aces 已被双写污染）；其中 4 处"删叶子"+ 1 处 `shotFreq` 现有 74 个 kind **无能力**，需新增 `unset_leaf` kind 并给 `weapon_mag` 加 float 分支。
> 适用场景：恢复被改坏的地面载具炮/弹、判断"哪些差异是改动 vs 版本演进"、找原始基线。
> 归档验证快照：`client/aces.vromfs.bin` 装机后 SHA256 = `6ea65d5b694a5eff…`（2026-12-10 17:04，第一批恢复后）。

---

## 1. 结论速查表

### 1.1 炮文件 13 处漂移（相对 `aces-original.vromfs.bin`，2026-11-01）

| # | 叶子路径（成员内） | 原值 | 当前值 | 处置 | 方式 | 批次 |
|---|---|---|---|---|---|---|
| 1 | `155mm_M107_HE/bullet/explosiveMass` | 6.98 | 1116.98 | 恢复 | `bullet` fields | 1（已装机） |
| 2 | `155mm_M107_HE/bullet/mass` | 43.1 | 2143.1 | 恢复 | `bullet` fields | 1（已装机） |
| 3 | `155mm_M107_HE/bullet/bulletCount` | 40 | 4000 | 恢复 | `bullet` fields | 1（已装机） |
| 4 | `155mm_M107_HE/bullet/recoilMultiplier` | **无** | 0.01 | 删除 | `unset_leaf`（需代码） | 2 |
| 5 | `155mm_M107_HE/bulletsCartridge` | **无** | 100 | 删除 | `unset_leaf`（需代码） | 2 |
| 6 | `bullet/bulletCount`（`<default>` 弹链） | 40 | 400 | 恢复 | `bullet` belt=`<default>` | 1（已装机） |
| 7 | `bullet/damage/shatter/useRealShatters`（`<default>`） | true | false | 恢复 | `bullet` shatter | 1（已装机） |
| 8 | `155mm_M107_HE_PF/bullet/bulletCount` | 40 | 400 | 恢复 | `bullet` belt=PF | 1（已装机） |
| 9 | `155mm_M107_HE_PF/bulletsCartridge` | **无** | 400 | 删除 | `unset_leaf`（需代码） | 2 |
| 10 | `bulletsCartridge`（炮顶层） | **无** | 10000 | 删除 | `unset_leaf`（需代码） | 2 |
| 11 | `bullets`（炮顶层） | **-1** | 100000 | 恢复 | `weapon_mag` bullets | 1（已装机） |
| 12 | `shotFreq`（炮顶层，发/秒） | **0.2** | **10** | 恢复 | `weapon_mag` shotFreq（需代码） | 2 |
| 13 | `fxWaterShockWave` | `dust_waterwave_big` | `dust_waterwave_small` | **不恢复** | —（版本演进） | — |

### 1.2 关键判断（跨版本横向对照，非单源）

- **三系共享同一炮文件**：`germ_pzh_2000` / `it_pzh_2000` / `it_pzh_2000_hu` 的 `commonWeapons[]Weapon.blk` 都是 `gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk`（归档内仅一份，无孪生）。炮级恢复**三国一起变**。
- **载具级携弹量**：德 100000（改坏）、意 60、匈 60；权威字段是载具 blk 的 `commonWeapons/Weapon/bullets`（不是炮文件里的 `bullets=-1` 占位）。
- **`fxWaterShockWave` 是版本演进，不是改动**：当前 2.61 归档里 22/22 门 155mm 炮全是 `small`；`big` 是 11-01 旧版本值。恢复它会造出唯一异类。
- **载具 blk 另有 26~28 处差异不恢复**：`stopSignalLights/*`、`MetaParts/…/part[252..]`、`gameData→gamedata` 大小写归一化等，意/匈同样出现 → 版本演进，盲改破坏 2.61 结构。

### 1.3 基线污染（重要）

| 归档 | `155mm_M107_HE` 值 | 可否当恢复源 |
|---|---|---|
| `client/aces.vromfs.bin` | 1116.98 / 2143.1 / 4000 / 0.01 | 否（就是现状） |
| `data/client-base/2.61.0.11/aces.vromfs.bin` | **同值（已双写污染）** | **否** |
| `work/backups/aces-original.vromfs.bin` | **6.98 / 43.1 / 40 / 无** | **是（唯一）** |

- `wtlib.BASE_ACES` 指向 `data/client-base/.../aces.vromfs.bin`，但它会被装机双写，所以**不能当"原始基线"**。
- `aces-original.vromfs.bin`（18,865,384 B，2026-11-01 21:31:26）是 2.61 升级**前**的包（26,149 vs 现在 26,540 成员），**只能当字段级原值来源，不能整包覆盖回滚**（会丢 391 个 2.61 新成员）。

---

## 2. 正确做法（分批，不得合并）

- **第 1 批（数据，现有 kind）**：8 处。`POST /api/save` 用下面 payload → `GET /api/pending` 核对 8 行 → `/api/install`。
- **第 2 批（需代码）**：5 处（4 删叶子 + shotFreq）。先合代码补丁 → 两处同步 → 重启服务 → 单独装机。

### 2.1 第 1 批 payload（已验证成功）

```json
{"changes":[
 {"kind":"bullet","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","belt":"<default>","index":0,"fields":{"bulletCount":40},"shatter":{"useRealShatters":true}},
 {"kind":"bullet","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","belt":"155mm_M107_HE","index":0,"fields":{"explosiveMass":6.98,"mass":43.1,"bulletCount":40}},
 {"kind":"bullet","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","belt":"155mm_M107_HE_PF","index":0,"fields":{"bulletCount":40}},
 {"kind":"weapon_mag","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","bullets":-1},
 {"kind":"vehicle_bullets","unit":"germ_pzh_2000","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","bullets":60}
]}
```

### 2.2 复验方法（逐叶回归，比 API 渲染可靠）

```powershell
$py = 'F:\warrr\...\runtime\python\python.exe'
$env:PYTHONDONTWRITEBYTECODE='1'
& $py -B -X utf8 diff_originals.py   # 逐叶 diff 当前 vs aces-original
# 第 1 批后预期：炮文件 13 → 6；germ_pzh_2000.blk 27 → 26（bullets 已回 60）
```

**坑**：`useRealShatters` 经 `/api/ammo` 渲染可能返回空串，别拿 API 当结论——**以归档逐叶 diff 为准**。

---

## 3. 代码缺口（第 2 批）

`_KIND_METHODS`（`server.py:9224-9301`）74 个 kind 里：
- 无"删叶子"能力（`custom_weapon_remove`/`bullet_remove` 删的是整记录/成员，不是叶子）；项目内已有原地 pop 先例（`_kind_dart_pen` `server.py:10381` 删硬度叶子）。
- **`shotFreq` 有现成 writer，无需改代码**：`weapon_reload` kind（注册 `server.py:9291`，实现 `_kind_weapon_reload` `server.py:13509-13534`）已用 `W.set_float(gun,"shotFreq",...)` 写射速。之前"全仓无 writer"是漏看该方法（`FIELD_RANGES` 里的 `shotFreq` 在 `server.py:303` 只是软提醒区间表）。

最小补丁（**只加 unset_leaf，约 45 行，已合并**）：
1. `server.py:9246` 附近注册 `"unset_leaf": "_kind_unset_leaf"`；
2. 在 `_kind_bullet`（`server.py:10193`）前实现 `_kind_unset_leaf`：按 `path` 逐段定位父 dict → 只删标量叶子（blk 值恒为列表，判断"列表头是否 dict"来拒绝块节点），拒绝多值列表，幂等，走 `_mirror_weapon_edit` 镜像。

铁律：改完两处同步（安装目录 ↔ `E:\DSH\_wt\WTModTool\Program`，SHA256 一致）+ 重启服务 + `py_compile` 语法检查。**禁止**绕过工具离线改归档（会破坏 digest 自检/备份/双写/清单事务链，见 wtlib 血泪规则第 5 条）。

---

## 4. 涉及文件/字段

- `gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk`
- `gamedata/units/tankmodels/{germ,it}_pzh_2000{,_hu}.blk`
- `server.py`：`_KIND_METHODS` 9224-9301、`_kind_bullet` 10193、`_kind_vehicle_bullets` 10043、`_kind_weapon_mag` 10969、`_mirror_weapon_edit` 8735、`_twin_weapon_rels` 8654、`FIELD_RANGES` 288-317
- `wtlib.py`：`set_bullet` 2771-2829、`Package` 819-929、血泪规则 1-19

---

## 5. 最终结果（2026-12-10 已装机完成）

**恢复 13 处 + 保留 1 处（版本演进）**，分两批装机，逐叶回归确认：

| 阶段 | 炮文件 diff | 说明 |
|---|---|---|
| 原始 | 13 | 交接只记 5 处 |
| 第 1 批（现有 kind，8 处）装机后 | 6 | 弹体三项 + `<default>`/PF bulletCount + useRealShatters + 炮级 bullets + 德系携弹 |
| 第 2 批（unset_leaf ×4 + weapon_reload，5 处）装机后 | **1** | 仅剩 `fxWaterShockWave`（版本演进，故意保留）；叶子数 base=1307 == cur=1307 |

**第 2 批 payload（可直接复用）**：

```json
{"changes":[
 {"kind":"unset_leaf","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","path":"155mm_M107_HE/bullet/recoilMultiplier"},
 {"kind":"unset_leaf","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","path":"155mm_M107_HE/bulletsCartridge"},
 {"kind":"unset_leaf","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","path":"155mm_M107_HE_PF/bulletsCartridge"},
 {"kind":"unset_leaf","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","path":"bulletsCartridge"},
 {"kind":"weapon_reload","blk":"gamedata/weapons/groundmodels_weapons/155mm_l52_user_cannon.blk","shotFreq":0.2}
]}
```

**已知坑（务必记）**：
1. `/api/pending` 只显示 `op=changed`，**不显示删除类改动**（删叶子后 pending.count 会漏掉删除项）；但 `dirty.aces` 已标记该文件、装机按 dirty 文件整包重打包 → **删除会落地**。判断"删没删"看 `diff_originals.py` 的叶子数（base==cur）或 `/api/ammo` 字段是否变空，别看 pending。
2. `unset_leaf` 删叶子判断：blk 值恒为列表，要按「列表头是否 dict」拒绝块节点（列表头 dict=块节点；len>1=多值列表），否则会误删整段。
3. 装机前 `ConvertFrom-Json` 读含中文 `_meta` 的 JSON 会被控制台编码搞坏 → changes 变 null、save 空转。批量 save 用**纯 ASCII 内联 body**。
