# CDK 官方手册全篇要点（56 篇）

> 来源：`E:\DSH\_wt\_cdk_md`（`官方WT-CDK-手册(有md文件).zip` 解压，War Thunder CDK 官方 Wiki 中英对照 Markdown 版，56 个 .md）。
> 用途：给未来 AI 会话查官方规则用。**改模查字段/路径/模型结构先看这里**，别靠猜。
> 生成：2026-12-08。全 56 篇精读完成，一篇不漏。

---

## 未来改模必须知道的 5 条硬规则（先看这个）

1. **路径决定单位类型**：自定义单位/武器必须落盘到 `WarThunder\content\pkg_local\gameData\...` 对应子目录——坦克 `units\tankmodels`（玩家用户车 `units\tankModels\userVehicles`）、飞机 `flightModels`、舰船 `units\ships`、武器 `weapons\...`、静态 `objectGroups`、可摧毁静态 `units\structures`；放错目录游戏找不到或拒启动。
2. **玩家只能用 `gameData\units`（坦克/舰船）模型；航空模型在 `gamedata\flightmodels`，玩家用会拒绝启动任务（AI 可用）**。只允许「复制现有单位 BLK 再改」，不能加第二炮塔、不能变形/删除模型部件，否则崩溃。
3. **BLK 字段类型后缀必须原样**：`t:`(文本加引号)/`r:`(实数)/`i:`(整数)/`b:`(yes|no)/`p2/p3/p4`(多值)/`c:`(颜色)/`m:`(矩阵)；写错游戏读不了。所有 ID/路径/文件名大小写敏感，官方约定**小写+下划线、无空格无连字符**。
4. **改武器/载具 = `include` + `@override`**：`include "#/develop/gameBase/gameData/units/tankModels/xxx.blk"` 导入整机，`"@override:字段"` 改值，`"@override:weapon_presets"{preset{...}}` + 预设内 `hideNodes{node:t="..."}` 移除部件（节点名在 AssetViewer `Node visibility` 查）；核心字段 `model:t=""`、`commonWeapons/Weapon{blk/emitter/speedYaw/speedPitch/bullets/limits}`、`engine{horsePowers:r}`、`expClass:t="exp_tank/exp_helicopter/..."`。
5. **自定义内容默认单人/离线**：除迷彩、瞄具、音效外修改**多人无效**（强行生效=作弊）；多人任务 512 KB 上限、玩家 30 秒后才能出生、禁 `imports`。改后重启游戏，勿运行中装 mod。

---

## 载具/模型/安装 高频要点速查（改模直接相关）

| 项 | 值 |
|---|---|
| 飞机单位路径 | `gamedata/flightModels`（游戏归档全小写 `flightmodels`） |
| 坦克单位路径 | `gamedata/units/tankmodels` |
| AI 低模履带/轮式 | `units/tracked_vehicles` / `units/wheeled_vehicles` |
| 舰船路径 | `units/ships` |
| 玩家用户车 | `units/tankModels/userVehicles`（文件名=某国预备坦克名） |
| 3D 模型字段 | `model:t=""` |
| 单位类型 | `subclass`、`expClass:t="exp_tank/exp_helicopter/..."` |
| 武器块 | `commonWeapons/Weapon{trigger blk emitter barrelDP breechDP speedYaw speedPitch bullets limits}` |
| 发动机 | `engine{horsePowers:r}` |
| 稳定器 | `gunStabilizer{hasHorizontal hasVertical horizontalSpeedLimitKPH verticalSpeedLimitKPH}` |
| 装甲/HP | `DamageParts{..._dm{hp:r}}` + `DamageEffects` |
| 飞机模型结构 | 图层 DM/GUN/LOD0-3/pilot/prop_side/nodes_gunner；DM 部件 `fuse_dm/wing_l_dm/tail_dm/engine#_dm/pilot_dm` 必须存在 |
| 坦克模型结构 | body/turret/gun + `*_dm`(DM) + `cls_*`(碰撞) + `*_xray`(XRAY) + `_dmg`(损坏) + skeleton(骨骼 root/bone_turret/bone_gun) |
| 安装 | 解压覆盖 `content` + `UserMissions`；机库改 `config.blk` 加 `hangarBlk:t=""` |
| 语言本地化 | `config.blk` 的 `debug{testLocalization:b=yes}` 生成 `lang`，`localization.blk` 的 `text_translation{lang:t=}` |
| 涂装 | `UserSkins\` + blk `replace_tex{from to}`/`set_tex{param:t="camo_skin_tex"}` |

---

## A_官方技术规范（18 篇）

### 1. 用户本地化说明
- `config.blk` 的 `debug{testLocalization:b=yes}` 生成 `lang`（*.csv + localization.blk）；CSV `;` 分隔、`" "` 包裹、UTF-8；加语言 `text_translation{lang:t="NewLanguage"}` + `language:t=`；须直接启动 `aces.exe`；视频配音 Theora OGG。
- 坑：编码不对启动必报错；只改当前语言列。

### 2. 本地化规范
- 复数 `{n} {n=month/months}`；变量占位符 `{gift}` 不译；快捷键图 `{{ID_*}}` 不译；printf `%s/%d/%.3f/%%` 全保留且顺序一致；标签 `<color=@…></color>`、`<b>` 成对原样。
- 坑：printf 顺序不可调换。

### 3. 音效修改
- `config.blk` 的 `sound{enable_mod:b=yes}`；文件放 `sound/mod`；Fmod Studio 创建。
- 坑：回滚改 `enable_mod:b=no` 并删 `sound/mod`。

### 4. 自定义涂装
- 路径 `War Thunder → UserSkins → <模板>`；blk `name:t="user"`、`replace_tex{from:t="us_camo_olive*" to:t="…"}`、`set_tex{from to param:t="camo_skin_tex"}`（固定迷彩 param 必填）；贴图正方形、边长 128~4096；alpha 黑=透明白=不透明。
- 坑：`set_tex` 缺 `param` 不生效；对 `_body/_turret` 用 `replace_tex` 降低入选战利品机会。

### 5. 自定义节日日历
- 游戏目录 `UserHolidays` 放 .blk；`VictoryDay{dateDM:ip2=9,5}`、`LunarNY23{dateDMY:ip3=22,1,2023}`；Settings→Other→Holiday Region。

### 6. 自定义机库
- `config.blk` 加 `hangarBlk:t="myhangar.blk"`；参数 `level:t/modelPos:p3/modelRotation:r/unitPos{hangarPlace:t=…}`；国家 tag 枚举 `country_usa/germany/…/china/israel/…`。
- 坑：启动器兼容模式装的客户端机库不工作。

### 7. 玩家自制瞄具分划
- 路径 `Documents\My Games\WarThunder\Saves\<uid>\production\UserSights`；`matchExpClass{exp_tank/…}`；BLK 类型后缀 `t/r/i/b/p2/p3/p4/c`；弹种 ID `ap_tank/apds_tank/apds_fs_long_tank/heat_tank/hesh_tank/atgm_tank/…`。
- 坑：类型错误读不了；`crosshair_distances` 三种写法不能混用。

### 8. 任务制作基础
- `missioned.cmd`；默认地点 `britain`；玩家机 `player_teamA→wing`；保存 `Ctrl+M` 到 `UserMissions\<name>.blk`；CSV 前缀 `usr_`。

### 9. 任务编辑器使用说明
- 快捷键 `Q/W/E/R/H/P/Ctrl+M`；触发器三树 Events/Conditions/Actions；物体组 `pkg_local\gameData\objectGroups\*.blk`。
- 坑：任务 `name` 全局唯一；`Target [unit] '' not found` = 未设玩家机。

### 10. 地点编辑器使用说明
- 快捷键 `P/1-6/[ ]/Tab/F1/F2`；高度图 Cell Size 2 的幂；细节高度图 ≤2048x2048 正方形。

### 11. 地点地图制作
- `daeditor`；导出 `content/pkg_local/levels/my_location.bin`；微细节每 level 恒定 12 张；坦克 bot 无 navmesh 不能移动。

### 12. Dagor引擎模型制作基础
- 3ds Max 2011+；`plugin.ini` 写 `[Directories] Dagor Engine Plugin=…`；贴图 .dds/.tga；飞机导出 `<name>.lod00.dag` 到 `<CDK>\develop\assets\gameres\aircrafts\<name>\`；参数在 `.folder.blk`。

### 13. 飞机3D模型（核心）
- 图层 `DM/GUN/LOD0-3/pilot/prop_side/nodes_gunner`；多边形 LOD0 50-150k/轰炸机 60-250k、LOD3 ≤150；重心世界原点、对称轴 Y=0、推力线 Z=0；未损毁拆 4 固定对象 `fuse/wing_l/wing_r/tail`；发射器 `emtr_inversion/emtr_break_wing/emtr_engine#/…`；DM 部件 `fuse_dm/wing_l_dm/wing1_l_dm/wing2_l_dm/tail_dm/engine#_dm/pilot_dm/tank#_dm/…`（`fuse_dm`、`wing_*_dm` 3 件、`spar_*_dm` 3 件必须存在）；贴图后缀 `_c/_a/_n/_dmg`。
- 坑：退化三角面/无平滑组/缺 DagorMat2 警告；UV 超 8x 平铺转换错误。

### 14. 飞机模型游戏内检查
- 目录 `<game>\WarThunderCDK\develop\assets\gameres\aircrafts\<name>\`；4 LOD + `_dmg2.lod0X.dag` + `_dm.dag` + `_anim.a2d`；飞行模型 `<game>\content\pkg_user\gameData\flightModels\<name>.blk` 加 `model:t=`。
- 坑：只能给尚无座舱的飞机建座舱。

### 15. 座舱3D模型
- 场景名 `<完整名>_cockpit.max`；单座 70-150K/双座 100-200K 三角面；仪表命名 `altitude_hour/speed/mach/…/fuel`；贴图组 `body/glass/gauges/gunsight/labels/boxes`。
- 坑：带 alpha 镂空字母的文字标记不允许（mip 侵蚀）。

### 16. 伪装战利品
- 每大更新 40 个用户迷彩进战利品；分辨率 8 倍数、最大边 128~8192；地面载具用 `set_tex`。

### 17. 坦克3D模型制作规范（核心）
- System Units=Meters（1 Unit=1Cm）；运动方向 X 轴；履带下沉 2cm；skeleton 层对象属性 `renderable:b=yes collidable:b=no collision:t="box" …`；DM/XRAY 层 `className:t="aces"`；飞脱前缀 `ex_`、后缀 `_dstr`；对象命名 `body/turret/gun_barrel/gun_mask/hatch/track/Antenna/ex_lantern/…`；骨骼 `root/bone_turret/bone_gun/bone_gun_barrel/bone_antenna`；DM 后缀 `*_dm`（`superstructure_*_dm/turret_*_dm/gun_mask_dm/gun_barrel_dm/engine_dm/fuel_tank_dm/transmission_dm/ammo_body_dm/…`）；CLS `cls_body/cls_turret/cls_gun`；XRAY `*_xray`；DMG `_dmg`(留原位)/`_dstr`(飞离)；LOD00 140k/LOD01 70k/LOD02 5k/LOD03 500；贴图车体 4096/炮塔 2048/主炮 2048x1024/履带 1024x512；炮管边数按口径(<30mm=12/30-45=16/45-120=24/>120=32)。
- 坑：奇数边数 LOD01 变形；DM 法线须朝外、部件 2 层壁、无缝隙。

### 18. 载具模型与贴图更新史
- 按版本列出模型/贴图被更新的载具清单，供迷彩作者修正旧涂装。

## B_早期开发者日志与示例任务（10 篇）

### 19. 游戏中启动自定义任务
- 多人需商城累计消费 >10 USD/EUR；`Copy mission URL → Custom battles → Create session → Missions by URL`；单人 `*.blk` 到 UserMissions。

### 20–27. 视频教程介绍页（7 篇）
- 均指向 YouTube 视频，无字段内容（模型编辑器篇提到可「修改和创建载具」）。

### 28. 示例任务·航线飞行
- `mission{name level=bulge type=singleMission}`；玩家机 `Class=p-39q_5 army=1 count=2 numInWing=2`；触发器 `periodicEvent/initMission` + `missionMarkAsWaypoint/moSetObjectiveStatus(status=2)/missionCompleted`。

### 29. 示例任务·狗斗
- 机场 `airfield_zone/airfield_start/airfield_end/spawn01-04`；变量 `holdOnTimer` Integer 每秒 -1；条件 `unitDistanceBetween/unitWhenStatus/varComponent`。

### 30. 示例任务·工厂防卫
- `level=stalingrad`；机场 `addAirfield(runwayStart/runwayEnd/army=1/+spawnPoint)`；中队 `squad` + `squad_members`（≤16）；轰炸目标 `structures class=dummy`（≤16）。

## C_任务编辑器进阶（9 篇）

### 31. 多人任务制作
- `mission{type:t="domination"}`；游戏类型 `gt_ffa/gt_mp_capture/…`；槽位 `armada + Class=dummy`（每队≤32）；出生点数 `customSpawnScore{…}` + 载具类型倍率键 `exp_bomber/exp_fighter/exp_tank/…`；重生限制 `customRules{name:t="sharedPool" …}`。
- 坑：任务上限 512 KB；玩家 30 秒后才能出生；禁 `imports`；单位上限 512 + objectGroups 1500。

### 32. 任务编辑器·坦克任务
- 坦克地图 `avg_` 开头；AI 属性 `unitSetProperties{accuracy/move_type=stand|navmesh/speed/…}`；移动 `unitMoveTo/unitSetRoute`；烟雾弹 `weaponTriggers` 输 `gunner2`。
- 坑：高质量地面单位对地最大射程默认 1000m，`unitSetGunProperties` 可提到 2000m。

### 33. 任务编辑器·变量
- 动作 `varSetBool/Int/Real/String`、`varModify(operator=inv/mul/add/subAB/…)`；字符串变量显示 `@变量名`。

### 34. 单人任务制作基础
- `player_teamA→wing` 唯一玩家机；`restoreType(attempts 4次/tactical control/manual)`；`fuelAmount(1=满油)`。

### 35. 单人任务炸弹引信延时
- `unitSetProperties → Attack params → bombDelayExplosion`（秒）。

### 36. 编辑器显示自定义单位
- 改 `config.blk` 追加 `path` 键：`"@override:units"{"@override:armada"{"@override:classes"{path:t="../content/pkg_local/gameData/flightModels"}}}`，同法 `tankModels→units/tankModels`、`ships→units/ships`。

### 37. 共享盘联机测试用户任务
- Google Drive 直链 + 短链 → 游戏内 `Custom Battle → Missions by URL`。坑：URL 过长必须短链。

### 38. 任务编辑器·触发器
- 三组件 Events/Conditions/Actions；事件 `periodicEvent/timeExpires/initMission`；条件 `unitWhenInArea/unitWhenStatus/unitDistanceBetween/…`；动作 `addAirfield/missionMarkAsRespawnPoint/unitMoveTo/unitAttackTarget/…`。
- 坑：部分条件/动作是遗留或坏的；舰船车队需 `shipTurnRadius/enableShipCollisionAvoidance`。

### 39. CDK参考手册（19465 行，全文核对）
- 是「快捷键/特效/图标/任务提示 ID 清单」，**不含 unit/weapon/BLK 字段表**。快捷键 `ID_*`（`ID_FIRE/ID_SENSOR_*/ID_THROTTLE_AXIS/…`）；特效命中 `hit_8_11mm_* … hit_391_480mm_*` + `_ap/_he`；图标 `ui/gameuiskin#...`；提示 `hints/...`。
- 坑：本文件**无 `t:/b:/i:` 类型后缀、无 unit/weapon/damage-model/location 字段表**——改模查字段须看 D 节 + A 节 13/17 篇。

## D_载具模型与参数（9 篇）

### 40. 修改现有地面单位与武器（核心）
- 反编译 `aces.vromfs.bin` → `aces_unpack_blk` 生成 `.bin_u`；单位路径 `content\pkg_local\gameData\units\tankModels\userVehicles`；`model:t=""`/`VehiclePhys{}`/`cockpit{}`/`engine{horsePowers:r=}`；武器 `commonWeapons{Weapon{blk trigger emitter speedYaw speedPitch bullets barrelDP breechDP limits{yaw:p2 pitch:p2}}}`；稳定器 `gunStabilizer{…}`；`weapon_presets{preset{name blk}}`；自定义武器 `gameData\weapons\groundmodels_weapons\*.blk`；弹丸 `bullet{mass caliber speed bulletType normalizationPreset hitpower{…} damage{kinetic{demarrePenetrationK …}}}`。
- 坑：玩家只能用 `gameData\units` 模型（航空模型玩家用会拒启动任务）；不能加第二炮塔/变形删部件（崩溃）。

### 41. 自定义单位制作（核心）
- objectGroup 模板 `className:t="composit" node{type name tm:m=[[…]]}`；路径 `pkg_local\gamedata\objectGroups\`；建筑（可摧毁）`model subclass:t="fortification" dynCollisionGeom hasExpl hasDmg2 DamageParts{armor45{body_dm{hp:r=100}}} DamageEffects{…}`；路径 `pkg_local\gamedata\units\structures\`；装甲类型 `armor10/armor45/steel/wood/RHA_tank/CHA_tank/…`；**单位目录映射 `flightModels(飞机)/units\tankmodels(坦克)/units\tracked_vehicles+wheeled_vehicles(AI 低模)/units\ships/weapons`**；`include "#/develop/gameBase/gameData/..."` + `"@override:字段"` + 嵌套 `"@override:texStreaming"{"@override:biasGroup[1]"{"@override:lqMipBiasHQ":i=3}}`；涂装 `skin{name replace_tex{from to}}`；AI 攻击需 `expClass:t=`（坦克 `exp_tank/exp_tank_destroyer/exp_SPAA/exp_heavy_tank`；飞机 `exp_bomber/exp_assault/exp_fighter`；舰船 `exp_torpedo_boat/…`）；移除部件 `hideNodes{node:t="node_name"}`。
- 坑：objectGroups 大多不可摧毁、HP 无法调；飞机/舰船/坦克高质量模型做 objectGroups 可能贴图/摆放异常。

### 42. 推力矢量控制实现
- interceptor 虚拟拦截面逐帧动画；命名 `nozzle1_1…/rudder_interceptor1_l/r` + `aileron_interceptor1_l/r`（`aileron_interceptor` 必须是 `rudder_interceptor` 子级）；FM `Ailerons{AnglesPitch:p2=25,25}` + `Engine0/1{Nozzle0{AileronsToThrustDeflection:p3 ElevatorToThrustDeflection:p3}}`。

### 43. Blender导出简单资产
- 插件 `\WarThunderCDK\dagor_cdk\pluginsBlender`；材质 `dagormat` shader `dynamic_layered→dynamic_simple`；导出 `assets/gameres` 右键 `Export gameRes [PC]`；产物 `content\pkg_local\res\pkg_local_`；命名 `yourmodename.lod00.dag`。
- 坑：仅支持非动画模型。

### 44. CDK导弹参数
- 属性卡 `loadFactorMax/rangeMax`；红外 `rangeBand0/rangeBand1/fov/lockAngleMax/…`；气动 `startSpeed/endSpeed/maxDistance/timeLife/CxK/finsAoaHor/finsAoaVer`。

### 45. AI直升机移动
- 航路点 `dummy_immortal`；动作 `unitLoadBehTree(loadType=t="tree" name=t="missionHitThePoint")` + `unitMoveTo(move_type=t="move")`。

### 46. 火炮俯仰角与炮塔转速修改（核心）
- 转速 `speedYaw:r`/`speedPitch:r`（°/s）；限位 `limits{yaw:p2=-180,180 pitch:p2=-3,19}`（yaw 第一=左、第二=右；pitch 第一=俯角、第二=仰角）；`limitsTable{lim1:p4=-180,-145,-2,60}`；完整 Weapon 含 `turret{head gun barrel gunnerDm linkedAnimPart{verNode verLimits}}`。
- 坑：仅单人；文件名必须与拥有的坦克 ID 一致。

### 47. 地面载具悬挂修改
- `suspension{}` 后加 `movableSuspension{speed:r maxSpeedForMove:r}`；子块 `clearance/roll/pitch`；负重轮 `wheel_X_Y{}`；`suspensionOffsets:p3=-0.12,-0.12,0.2`（第一值勿改、第二=向上米数、第三=向下米数）。
- 坑：第二三参数不建议超 2 单位、第一参数完全不要改。

### 48. 自制模型启用直升机UI
- 单位 blk 加 `expClass:t="exp_helicopter"`。

## E_场景视觉与发布（7 篇）

### 49. 伪装网制作
- 伪装网继承基础贴图颜色；用 `set_tex` 把炮/炮塔/车体贴图加入伪装。坑：着色器贴图替换目前不可用于自定义伪装。

### 50. 启用极光
- `customWeather{aurora_borealis{enabled:b=yes top_height top_color bottom_height bottom_color brightness speed luminance …}}` + `stars{latitude:r longitude:r …}`。坑：务必最后编辑该文件。

### 51. 地点卡通渲染
- 地点文件 `shader_vars{toonshading:b=yes}`；坑：无多人模式；着色器只对飞机/直升机正常生效。

### 52. 地点编辑器基础说明
- `LocationEd/dagored`；快捷键 `W/S/A/D/E/C/Q/Z`；高度图 Cell size 默认 1024m；导出 `content/pkg_local/levels`。

### 53. 本地化Mod进阶指南
- `config.blk` 的 `debug{testLocalization:b=yes}` 生成 `lang`；CSV `;` 分隔、表头 `"<ID|readonly|noverify>";"<English>";…`；printf `%d/%s/%.3f/%%` 不可删改；加语言 `text_translation{lang:t=}` + `language:t=` + 每 CSV 表头加列；加文件 `locTable{file:t="%lang/modded_units.csv"}`（靠后覆盖靠前）；载具命名 4 条目 `_shop/_0/_1/_2`。
- 坑：部分变音符号/印地语/楔形文字不渲染；颜色标签在部分选择器不渲染。

### 54. 用户Mod安装
- 解压直接放 War Thunder 目录覆盖 `content` + `UserMissions`；机库 `config.blk` 加 `hangarBlk:t=""`。坑：Xbox/Playstation 无法装；Linux 区分大小写；Mac 启动 content 被清。

### 55. CDK更新公告（2026-09-18）
- 支持新高度图存储系统、3ds Max 2027、daEditor/Asset Viewer UI、数值输入框数学表达式。

## F_页面类（2 篇）

### 56. 旧地址别名
- 用户本地化旧地址页（CSV/BLK/视频配音），同 §1。

### 57. CDK版本历史
- 2026-09-18（同上）；2026-05-25 修复 Object Properties 选单位类别；2024-11-27 支持 2.41/3ds Max 2025；2024-07-24 splineclass 与贴花着色（旧地点须重导出）；2023-12-06 停旧 Blender 插件；2022-03-28 新 smoothness（反相 roughness）、支持 .tif。

---

## 关键结论（改模相关）

- **改模查字段级参考**：看 D 节（40 修改现有单位、41 自定义单位、46 炮塔转速）+ A 节（13 飞机模型、17 坦克模型）。**CDK Reference（§39）只是快捷键/特效/图标/提示 ID 清单，没有 BLK 字段表**。
- **路径规则**（§41 权威）：飞机 `flightModels`、坦克 `tankmodels`、AI 低模 `tracked_vehicles/wheeled_vehicles`、舰船 `ships`、武器 `weapons`、静态 `objectGroups`、可摧毁静态 `units/structures`。
- **玩家只能用 `gameData\units` 模型**，航空模型玩家用会拒启动任务。
- **BLK 类型后缀**：`t/r/i/b/p2/p3/p4/c/m`，写错读不了；大小写敏感、小写+下划线。
- **改载具 = 复制现有 blk + `include`/`@override` + `hideNodes` 移除部件**。
