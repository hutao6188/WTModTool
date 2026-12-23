# 导引头视角与载具 `gunnerOpticFps`（2026-12-23，来自群友反馈）

> 来源：用户转来的四份反馈记录（2026-12-19/20，JH-7 + GROM-B 导引头视角）。群友用 WTModTool 给
> 歼轰-7 挂上 GROM-B 后：导弹能挂、能锁地、能发射，但导引头视角看到机身蒙皮/全黑。此前四轮
> 改 emitter / ShowNodes / pylonEjectionVel / trigger 都无效——真正缺的是载具的光学设备。

## 根因一句话

**导引头视角 = 弹体的 `gunnerOpticsName` 与载具 `gunnerOpticFps` 里的 `name` 匹配。**
不是发射点、挂架、emitter、ShowNodes、trigger 能决定的。

- 弹体：`gamedata/weapons/rocketguns/rs_grom_b.blk` 的 `rocket[...]/gunnerOpticsName = GROM_B`，
  `guidanceType = optical`。容器 `rs_lau_117_grom_b.blk` 只有 `blk` 引用，没有 optics 字段，
  所以要递归到子弹药才能拿到名字。
- 载具：`gamedata/flightmodels/<unit>.blk`（unit blk）的 `gunnerOpticFps/<槽位>`：
  - `name` = 光学设备名（必须等于弹体 `gunnerOpticsName`）
  - `head` = 模型骨骼节点名（相机挂点，必须是该机模型里真实存在的节点）
  - `pos` / `angularLimits` / `opticType` / `crosshairPreset` / `turretNo` 等。
- 对照：
  - J-22M1A（GROM-B 原生）：`gunnerOpticFps/TV2` → `name=GROM_B`，`head=optic1_turret`，
    `pos=(0.8,0.3,0)`，`angularLimits=(-15,15,-15,15)`，`opticType=tv`，`crosshairPreset=test_crosshair`，
    `turretNo=0`。J-22 的 unit blk 与 fm blk 里都有这组（别把“只在 fm 里”当通例）。
  - JH-7A：unit blk 的 `gunnerOpticFps` 有 TV/KH-29T、TV1/LS6_IR、TV2/KD-88 TV、Target；
    它的 `gamedata/flightmodels/fm/jh_7a.blk` 里没有。
  - JH-7（反馈的问题机）：unit blk 与 fm blk 都没有 `gunnerOpticFps`；模型 xray 查
    `/api/mesh/jh_7?xray=1` 确有 `optic1_turret`（还有 `optic1_gun`）。所以能加 TV2 且能用
    `head=optic1_turret`；`optic2_turret` 是 JH-7A 的节点，JH-7 没有。

## 旧代码为什么会踩

WTModTool 全仓库原先没有 `gunnerOpticFps` / `gunnerOpticsName` 的处理。挂载页的
`hardpoint_add_ammo` / `hardpoint_replace` 只负责武器链（mesh/emitter/挂架/触发方式/wpcost），
把带光学制导的 GROM-B 挂到本来没有光学设备的 JH-7 上时，不会补 `gunnerOpticFps`；游戏找不到
名为 `GROM_B` 的光学设备 → 用默认载具相机 → 看起来像“相机钻机体/全黑”。只盯 emitter 会一直修不好。

## 工具侧修复（fix372，2026-12-23）

新增 `app/kinds/loadout/seeker_optics.py` → `ensure_seeker_optics(store, unit, weapon_rel, source_rel=None)`：

1. 从新武器（含容器递归到 `mount_ammo_node` 解出的子弹药）收集所有 `gunnerOpticsName`。
2. 先查目标载具 unit blk（以及 fm blk，兼容某些机型把 optics 放 FM 的写法）有没有同名条目；
   有就跳过。
3. 没有 → 从 **原生能挂同一武器/容器的载具**（char `wpcost` 的 `weapons` 里含同一
   `wpcost_weapon_key` 的机种）找 `gunnerOpticFps` 同名条目；并用目标模型节点名校验条目的
   `head`（不存在就继续换下一台 donor）。GROM-B 的 donor 命中 `j_22m1a/TV2`。
4. 用 `copy.deepcopy` 复制 donor 条目到目标 unit blk 的 `gunnerOpticFps`（没有该段就
   `W.DictSection()` 新建；key 冲突时 TV2→TV2_2…），**不动**任何 emitter/ShowNodes/trigger。
5. 找不到 donor / head 不兼容：不硬造，返回 `warnings`（挂载仍成功），需要人工处理。

接线：
- `hardpoint_add_ammo` 末尾调用并返回 `optics` 信息；
- `hardpoint_replace` 末尾同样调用；
- `app/store/links/fields.py::_validate_weapon_chain` 把本次已经解析好的模型节点表
  `_last_model_nodes` 留给同轮 helper 复用，避免一次保存里重复解 GRP（冷缓存实测从 31.0s → 13.0s）。

## 实测（2026-12-23，现行 F: 离线游戏，HTTP 内存态，未装机）

- `POST /api/save {changes:[{kind:"hardpoint_add_ammo", unit:"jh_7", blk:"gamedata/weapons/containers/rs_lau_117_grom_b.blk", newId:"rs_lau_117_grom_b_t3", slotIndex:2}]}`
  - HTTP 200，13.0s，`ok=true`，`newRel=.../rs_lau_117_grom_b_t3.blk`，`attached=WeaponSlots[2]`；
  - `result.optics = {names:["GROM_B"], added:[{name:"GROM_B", key:"TV2", donor:"j_22m1a", donorKey:"TV2"}], matched:[], warnings:[]}`。
  - `/api/pending`：5 条 / 3 文件，其中 `gunnerOpticFps` 为 `新增段落（7 个字段）`（= J-22 TV2 的 7 字段）。
- 测试后 `POST /api/reload` 丢弃内存改动、清草稿：`/api/pending`=0、draft=false；**没有装机**，F: 游戏存档
  保持原样（JH-7 仍没有 `gunnerOpticFps`，等待用户下次挂载时自动补，或由用户决定是否装机）。
- `selftest_fix372.py` 全通过（静态接线 + 合成树递归/解析/唯一 key）。
- 回执/证据：`E:\DSH\team\work\wtmodtool\jh7_seeker_fix\`（`REPORT.md`、`add_test_t3_response.json`、`add_test_pending.json` 等）。

## 边界 / 后续

- 本次只在**新挂载 / 换弹**时自动补。旧版工具已经造成的“缺 optics”存档：把该 GROM-B 挂载删掉
  再挂一次即可；如果要做“一键修复已有挂载”的按钮/命令，可复用 `ensure_seeker_optics` 对当前
  已挂弹药逐个扫。
- donor 找的是原生同武器载具；用“由工具复制出来的用户克隆弹”挂到另一台机时，wpcost 可能查不到
  原生候选，会退化为全量扫 air 机种（较慢）或 warning；不要在这个路径上硬造 `head`。
- `head` 校验只看节点存在；donor 的 `pos` 是相对该机模型的坐标，跨机型复制不保证位置视觉完美
  （GROM-B→JH-7 的 `(0.8,0.3,0)` 来自原生 J-22 的 TV2，模型 `optic1_turret` 已在 JH-7 核实存在）。
- 若将来游戏版本把 `gunnerOpticFps` 移到别处，记得同步改 `seeker_optics` 的读取位置。
