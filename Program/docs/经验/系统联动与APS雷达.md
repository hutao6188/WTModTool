# 系统联动 / APS 弹速 / 飞机雷达换型（2026-12-12）

## 一、系统联动（改一处、相关面板同步）

> 用户痛点：很多"联动"输入框没写联动——改干扰弹，其它页不刷新、本页联动数据也不变。

### 根因（排查结论）
- 前端**无事件总线**：22 处 inline `oninput` + 21 处各自 `addEventListener`，各写各的；
- 保存只收**当前页 DOM**（`collectChanges()` 按 tab 抓 `#tabbox [data-*]`）；
- 后端**无字段别名/依赖表**：每个 `_kind_*` 只写一个存储，跨存储（unit blk / weapon blk / wpcost / catalog / sensor / counterMeasures）无同步声明。

### 实现（三层）
1. **后端** `Store.FIELD_LINKS`（6 组：ammo/cm/armor/radar/aero/power，每组 label/fields/stores）+ `Store.CHANGE_GROUPS`（60+ 个 change kind → 组）；`/api/save` 成功后返回 `touched:[{group,label,fields,stores,kinds}]`。
2. **前端** `afterSave(touched)`：`/api/save` hook 到 `_apiRaw`，按 `LINK_PANEL_REFRESH` 按组重渲染（ammo→renderAmmo、cm→renderAirPayload、armor→renderArmor、radar→refreshRadarFieldsPanel、aero→renderAirAero、power→renderAirPower），仅当前页签匹配时重取。
3. **前端** `data-link="group|key|field"`：同值输入框在 oninput 时互相镜像（已覆盖 装甲↔3D 侧栏、干扰弹发射器、雷达详细字段、wpcost 补给 ammoCount）。

### 双存储语义（重要，别搞混）
- **携弹量** = unit blk `Weapon.bullets`（实际携带）；**备弹 ammoCount** = wpcost 补给口径（改了不改游戏携带量）——两套语义不同，UI 已标注。
- **干扰弹发射器 bullets** = `gamedata/counterMeasures/*.blk`（全局共享）；**挂载配额** = 载具 blk——两套不同步。
- 同步写开关（syncSupply 双写）本轮未做，下一轮。

## 二、APS（主动防御系统）弹速可调

- `ActiveProtectionSystem` 关键字段：`reactionTime/reloadTime/rearmTime/shotCount`、**`targetSpeed=Float2(min,max)`（能拦截的目标弹速范围，不是拦截弹自身速度）**、`verAngles=(min,max)`/`horAngles`、`model`、`LeftModule/RightModule{sensorPos,dmPart,shotCount,distance}`。
- `W.set_aps` 已支持 `targetSpeed/verAngles/horAngles` 的 `[min,max]` 写法。
- **P0 教训**：APS 面板 input 之前**不在 `collectChanges` 里 → 点全局"保存并安装"会丢掉 APS 改动**（改了不生效）。修：`collectChanges` 补 APS 收集块（顶层 `data-aps-f` + module `data-aps-mf` + 向量 `data-aps-vec`）+ 写后 `renderElectronics()` 刷新 data-orig。

## 三、飞机雷达换型（换不同型号雷达）

- 单位 blk `sensor{blk="gamedata/sensors/<雷达>.blk", dmPart=radar_dm}`。
- **机制早就有**：`avionics._inj_radar()`（删旧 radar sensor → 插新 blk → 缺 radar_dm 时注入 DamageParts）+ `radar_catalog()`（分组列型号）+ 前端雷达型号下拉 + `refreshRadarFieldsPanel()`。
- 本轮补：目标雷达文件存在性校验（归档里没有该 sensor blk 直接报错，避免换出坏引用）+ "换雷达只改本机引用；sensor blk 全局共享，改参数影响所有用它载具"提示。
- 注意：换型只改**本机 sensor 引用**，不复制传感器文件（sensor blk 是全局共享的）。
