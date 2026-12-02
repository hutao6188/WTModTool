# WT 改模工具（战雷离线版 / 网页版）

> 版本：v1.1.0

本目录是**战争雷霆离线版（WOP 0.9.5 / client 2.61.0.11）**的网页改模工具。
功能页面：**装甲模块编辑**、**弹药 / 弹链编辑**、**3D 装甲视图（按需解码）**、**飞机（装甲/舵面/蒙皮）**、**动力与炮塔编辑**。

```
E:\DSH\_wt\WTModTool\
  wtlib.py         核心库：vromfs/blk 读写、按需读成员、打包装机、备份/回滚、完整性校验
  server.py        网页服务（HTTP + JSON API + 静态页），端口 8850
  grp.py           载具模型包 GRP2 读取（只读；资源级 zstd 自动展开）
  dynmodel.py      Dagor dynModel / GeomNodeTree 解码（顶点/索引/meshopt/LOD/rigid/骨架）
  oodle.py         Oodle 解压（可选依赖 daKernel-dev.dll，缺失时优雅退化）
  meshsrv.py       一台载具 → 可点网格 + 装甲值映射 + 分层/损毁状态分类（内存 LRU，最多 4 份）
  web/index.html   前端（装甲 / 弹药与弹链 / 3D 装甲视图 / 飞机 / 动力与炮塔 五个页签）
  web/vendor/      three.module.js + OrbitControls.js + viewer3d.js（本地，离线可用）
  check_contrast.py  对比度检查（改完 UI 必跑，必须全过）
  selftest_mesh.py   3D 网格自测（顶点/索引/子块/bbox/命中率/分层/残骸，默认虎王 H + 斐迪南两台）
  selftest_js.py     前端自测（node --check 全部脚本 + 无头验证筛选/透明度纯逻辑 + UI 结构）
  selftest_api.py    HTTP 接口自测
  daKernel-dev.dll Oodle 解压用的 Dagor 官方库（见 4.5 节；没有它 3D 视图会退化报错）
  names.py         载具 ID → 显示名
  网页版.bat       启动器（独立进程起服务 + 开浏览器）→ 桌面快捷方式指向它
  启动.bat         命令行版（读字段 / 改马力 / 打包自检）
```

---

## 1. 怎么用

双击桌面 **「WT改模工具（网页版）」** → 指向 `网页版.bat`：用 `Start-Process` 把服务起在**独立隐藏进程**里
（关掉那个黑窗口也不影响），等 `/api/status` 就绪后自动开浏览器；已在跑就直接开浏览器。
端口上已有实例时服务会自己退出（不会抢 8850 端口）。

也可以手动起：

```
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\server.py
```

- **启动约 8~10 秒**：服务只打开三个容器（`aces` / `char` / `lang`），不整包解包；读哪个成员就解哪个。
- 左侧选载具（陆战 1377 / 空战 1665 / 海军 779，可按国家+搜索过滤），右侧四个页签共用这台车。
- 改完点 **应用改动（进内存）**（只改内存，不碰磁盘），再点 **保存并安装到游戏**。
- **安装前必须完全退出游戏**：运行中的 `aces.exe` 锁着 `aces.vromfs.bin`，服务会直接拒绝装机并提示。
- 装机约 **2.5~3.5 分钟**：整包解包 → 写改动成员 → 重打包 → digest 自检（26,343 个成员逐一比对）
  → 备份 `work/_before-<tag>-<时间戳>/` → 双写 `client/` + `data/client-base/` → 更新
  `data/client-build.json` → 七项完整性校验。

### 回滚
页头 **备份 / 回滚** 按钮列出所有 `work/_before-*`，点一条即可回滚；
回滚会先把"当前"状态存成 `work/_before-restore-*`，所以回滚本身也能回滚。
命令行等价：`python wtlib.py backups` / `python wtlib.py restore <备份目录>`。

---

## 2. 装甲模块页

**重要提示（页面上也写着）**

> 抗穿看 `armorQuality`，不要看 X 光里的『该处装甲参数』——那是几何采样值（含倾角的等效厚度），
> 与实际穿深判定无直接关系。改 `armorThickness` 只会改 X 光里显示的『厚度』。

- **X 光式部件树**：按 `hull / turret / mask / 其它` 分组列出 `DamageParts` 里的全部 `*_dm` 部件，
  点一个就在右侧表格里高亮滚动过去。
- **部件表**：`armorThickness`、`armorQuality`（★前两列可直接编辑）、`armorClass`、
  `armorEffectiveThicknessMax`、位置组。子件没写自己的值时显示为**继承组值**（标 `继承组值`）。
- **批量按位置设 quality**：按名字自动分组 —— `front/mask/shield/trunnion` → 正面组、
  `side/back` → 侧面组、`top` → 顶部组、`bottom` → 底部组；弹窗填四组数值，一次写入。
- **排除非装甲件**（默认勾选）：跳过 `track_* / wheel_* / ex_armor_* / gun_barrel* / decor_*`。
- **隐藏内部件**（默认勾选）：隐藏 `ammo / crew / fuel_tanks / equipment_body_turret / power_block`
  这些乘员-弹药-设备部件（虎王 385 个部件里 300+ 是这些）。
- **同时写组默认值**（可选）：给分组节点也写一份，供"没写自己值的子件"继承。
- 「组默认值」折叠面板可以单独改某个分组的默认 `armorThickness / armorQuality`。

---

## 3. 弹药 / 弹链页

数据链：`载具 blk → commonWeapons/Weapon/blk`（坦克/舰船）或
`WeaponSlots/WeaponSlot[n]/WeaponPreset/Weapon/blk`（飞机）→ 炮文件（`gamedata/weapons/**`）。

- **弹链 = 炮文件里的一个顶层 section**（地面/舰炮，如 `35mm_gepard_APFSDS`），
  里面的 `bullet` 是**列表**，每项是一个弹种块；飞机机炮没有具名 section 时，
  顶层 `bullet` 列表就是那条"默认弹链"。
- 每发弹可改：`mass`、`explosiveMass`、`bulletCount`、`shatter.countPortion`、`useRealShatters`；
  点「展开」还能改 **5 段 `segment`**（`countPortion / penetrationScale / radiusScale / damageScale / angles`）、
  `hitpower` 的每个 `p2`（穿深系数, 距离）、`damage.kinetic` 的德马尔系数。
  > `shatter` 的 `segment` 是 **5 个重名节点**，只改一个等于只改 20%。
- **弹夹长度**三处可改：
  - `bulletCount`（每发弹的条数，Σ = 弹夹长度，如猎豹 4×160 = 640）
  - `bulletsCartridge`（该 section 的整条弹链装填数）
  - `ammoCount / maxCount`（`char:config/wpcost.blk → units/<unit>/modifications/<belt>`，
    决定"游戏里能带多少发"）
- **整条弹链 ×N**：一次把 `explosiveMass / mass / countPortion / hitpower` 乘以倍数。
- **新增弹种**：
  1. `deepcopy` 一个真实存在的同类弹种（section 或单发弹）；
  2. 改名字（自动/手动加 `_user` 后缀），**原地写回同一父节点**；
  3. 复制一条真实 lang 条目生成新键（`lang/units_weaponry.csv` 的 `<弹种名>` /
     `weapons/<炮名>`，或 `lang/units_modifications.csv` 的 `modification/<弹链名>`）；
  4. 可勾选"并入某条弹链"（把新弹块的 `bullet` 追加进目标弹链）；
  5. 可勾选"注册到弹药列表"（同时往 `char: wpcost.modifications` 与
     `char: config/modifications.blk` 的 `effects.additiveBulletMod` 里登记，
     否则游戏弹药选择里不会出现新弹）。
- 炮文件的 `weapon.bullets / bulletsCartridge`（整门炮共用）也可以改。

---

## 4. 动力 / 炮塔页

| 目标 | 位置 | 实证 |
|---|---|---|
| 坦克马力 | `VehiclePhys/engine/horsePowers`（+`maxRPM`） | 实测生效（虎王 600 → 5500） |
| 炮塔转速 | `commonWeapons/Weapon/speedYaw / speedPitch`（度/秒） | 实测生效 |
| 飞机引擎 | `flightmodels/fm/<unit>.blk` 的 `EngineType0.Main.Thrust` | 见下方注意 |

**飞机引擎注意**：`Thrust` 单位是**牛顿**（5000 kgf = 49000 N）；`ThrustMax` 是**按高度/速度的表**，
不能替换成标量；`Mode0..4/ThrustMult` 会乘到实际输出上，改了 `Thrust` 要把倍率设为 1.0。

---

## 4.4 飞机页（装甲 / 安定面舵面系数 / 蒙皮等效厚度）

选一台**空战**载具 → 点页签 **飞机**。三个区：

| 区 | 数据在哪 | 可改什么 |
|---|---|---|
| 装甲区 | `gamedata/flightmodels/<unit>.blk` 的 `DamageParts`（分组名 = 材质类）+ 共享库 `gamedata/flightmodels/dm/armorclasses.blk` | 部件 `hp` / `genericDamageMult` / `fireProtectionHp`（只改本机）；材质类 `armorThickness` / `armorThrough` / `armorQuality`（**全局**） |
| 损伤区 | 同上（蒙皮材质 dural / c_dural / dural40 等） | 蒙皮等效厚度 + 部件 HP |
| 气动区 | `gamedata/flightmodels/fm/<unit>.blk` 顶层 + `Areas` / `Focus` / `Aerodynamics`（`Stab` / `Fin` / `Fuselage`） | 副翼/方向舵/升降舵 `EffectiveSpeed`、`Sens`、`PowerLoss`、偏转限位 `*Angles`、安定面/垂尾几何、面积、焦点、各翼面气动系数 |

**飞机与坦克装甲结构不同（重要）**：坦克每个部件自带 `armorThickness/armorQuality/armorClass`；
飞机的 `DamageParts` 部件节点**只有** `hp`（结构生命值）+ `genericDamageMult`（伤害倍率）+
`fireProtectionHp`（防火 HP），**装甲值按「材质类」分组**——分组名（如 `armor10` / `steel_pilot` /
`glass90` / `c_dural7`）就是 `armorclasses.blk` 里的材质键，那里才有 `armorThickness`
（物理厚度 mm）与 `armorThrough`（**等效抗穿厚度 mm**，真正决定能不能打穿）与
`armorQuality`（抗穿质量系数，玻璃 0.2 / 铝合金 0.42~0.5 / 钢 1.0 左右）。

⚠ **`armorclasses.blk` 是全局材质库**：改一处材质（如把 `armor10` 厚度改成 13）会影响
**所有**用该材质的飞机（me-262、fw-190、… 都用 `armor10`）。页面上已用红色标签标出「改材质 = 全局生效」。

蒙皮等效厚度（实测值）：`dural` 0.5 mm、`dural2` 0.4 mm、`dural3` 1 mm、`dural7` 2.5 mm、
`dural40` 7 mm（翼梁）；复合 `c_dural3 = 90% dural + 10% dural3`（舵面）、
`c_dural7 = 90% dural + 10% dural7`（机身/机翼蒙皮）。

**哪些飞机有装甲**：实测扫全部 1665 台空战单位，1654 台 `DamageParts` 含 armor/steel/glass
防护材质组（几乎全部战斗机/攻击机/轰炸机都有座舱钢板、防弹玻璃、油箱/发动机装甲）；
仅 5 台微型侦察/察打无人机（`uav_inf_*` / `ucav_recon_micro*`）是纯蒙皮无装甲，另有 2 台无
`DamageParts`、4 台读取失败。

### 新 API / 改动类型
- `GET /api/air/<unit>`：返回 `armor.groups`（材质 + 部件）、`aero`（top/areas/focus/
  aerodynamics/stab/fin/fuselage）、`stats`、`docs`。
- 改动类型（走现有 `/api/save` → build/install 流水线）：
  ```jsonc
  {"kind":"air_part",    "unit":"me-262a-1a", "group":"c_dural3", "name":"aileron_l_dm",
   "hp":15.2, "genericDamageMult":0.3, "fireProtectionHp":null},
  {"kind":"air_material","material":"armor10", "armorThickness":13, "armorThrough":13,
   "armorQuality":null},                      // 全局！影响所有用 armor10 的飞机
  {"kind":"air_aero",    "unit":"me-262a-1a",
   "top":{"AileronEffectiveSpeed":550,"ElevatorAngles":[32,24]},
   "areas":{"Stabilizer":2.2}, "stab":{"lineClCoeff":0.09}}
  ```

---

## 4.45 电子模块页（勾选子模块）

坦克 / 飞机 / 舰船页签都多一个 **电子模块** 页签，进去是**勾选（checkbox）子模块列表**。
数据在 `char/config/wpcost.blk → units/<unit>/modifications/`（每车「能不能装 + 经济字段」），
效果定义在 `char/config/modifications.blk`（全局，已存在）。

- **勾选 = 加装**：给该车 `wpcost/modifications` 加该改装件条目——`deepcopy` 一台真实装配该键的
  载具的条目，删 `prevModification` / `weaponUpgrade*`、把 `value/costGold/openCostGold/reqExp/
  repairCostCoef` 清零成「免费开关」（存在即生效）；**取消 = 删除该键**。
- **改动只进内存**，点右上角「保存并安装到游戏」走既有 build→install 流水线落盘。

**实测电子设备清单（扫全部 3472 台载具 modifications + 对照 modifications.blk，去重后分类）：**

| 分类 | 键名 | 说明 |
|---|---|---|
| 激光测距仪 | `modern_tank_laser_rangefinder` / `tank_rangefinder` / `modern_tank_stereo_rangefinder` / `laser_rangefinder_lws` / `laser_rangefinder_lws_sep` / `laser_rangefinder_ircm_lws_t_90a` | 激光/光学测距，LWS/IRCM 为激光告警/红外对抗 |
| 激光测距仪（海军） | `ship_rangefinder` | 舰炮光学测距 |
| 夜视/热成像 | `night_vision_system`（其 image 就是 thermal_sight.avif，即热成像观瞄）/ `heli_night_vision_system`（直升机）/ `night_vision_system_panther_2` / `night_vision_system_upgrade_nv_to_thermal` | 夜视升级为热成像 |
| 观瞄改进 | `improved_optics` | improvedOpticsMult=1.3 |
| 雷达/告警 | `Radar_warning_receiver_system`（RWR，仅 modifications.blk 有定义、wpcost 0 装配） | 雷达告警接收机 |

**诚实边界（实测）**：wpcost/modifications 里**没有**独立的「弹道计算机」（ballistic/fire_control/
computer/targeting 全 0 命中）、**没有**独立的「热成像」改装件（thermal/flir/imaging 全 0 命中）；
所有电子设备条目都**没有 generation/gen 字段**，故不提供分代下拉，只做勾选开关（不硬造代）。

- 新 API：`GET /api/electronics/<unit>`（返回按 kind 过滤的可装电子设备 + 已装状态 + 说明）；
  改动类型 `{"kind":"electronics","unit":"...","key":"...","on":true|false}`。

---

## 4.5 3D 装甲视图页（按需解码 · 临时渲染）

### 用起来
1. 左侧选一台坦克 → 点页签 **3D 装甲视图**。
2. 左键拖动旋转、滚轮缩放、右键平移。
   **单击** = 选中一块装甲；**双击** = 选中 + 把镜头缩放到这块（也可以点左上「缩放到选中」）。
3. 右侧面板：**所属层 / 所属部位 / 状态** + 标称厚度 / 装甲质量 / 装甲材质 / 有效厚度上限
   （后四项能改，和「装甲」页签改的是同一批字段）。
4. 改完点右上角 **应用改动（进内存）**，再点 **保存并安装到游戏**（和其它页签一样）。
5. 颜色 = 装甲质量热力：**蓝(≤0.5) → 绿(1.0) → 红(≥2.0)**。
   blk 里没写 `armorQuality` 的板按游戏缺省 **1.0** 上色（所以初始是绿的，
   把哪块调高哪块就发红，一眼看出被动过）。
6. 表格 ↔ 3D 联动：在「装甲」页签的表格里点某一行，再切到 3D 页签，
   会自动选中并高亮那块；反过来在 3D 里点部件，切回表格也会高亮对应行。
7. 「隐藏车体底图」把半透明的**车体底图粗块**关掉（真正的装甲部件不受影响），方便看附加装甲块。

### 三份模型（几何到底从哪来）
```
单位 blk 的 model 字段 → res/tanks/<国别>_<model>.grp
   ├─ <model>_dmg            DynModel：伤害模型，节点名 = DamageParts 部件名    → 可点选、可改装甲
   │    ├─ *_dmg             完好状态（部件还在）
   │    └─ *_dstr / _burn / _dead / _destroyed / _wreck   损毁状态（打掉后的残骸）
   ├─ <model>_dmg_skeleton   GeomNodeTree：每个部件的世界矩阵                  → 用来摆位
   ├─ <model>                外观模型 DynModel：
   │    ├─ LOD2               车体底图粗块（@root / bone_turret / 负重轮…）
   │    └─ LOD1               只挑"伤害模型里只有残骸"的那些板，单独建一份完好替身
   └─ <model>_xray（默认不解）X 光模型：发动机 / 弹药架 / 乘员 / 炮闩 / 复合装甲层 → 内部模块
```
* 只有**打开这个页签**时才解码这一台（`/api/mesh/<unit>`），解完结果放进程内存，
  `OrderedDict` LRU **最多 4 份**（同一台车"带 X 光/不带"算两份），超了丢最久没用的；进程退出即消失。
* 磁盘上不写任何模型/顶点/索引文件，游戏目录一个字节都不动。
* 顶点按 LOD1（伤害模型）/ LOD2（车身底图）/ LOD1（完好替身）/ LOD0（X 光）×子块去重后合并。
* 外观模型里**和伤害模型重复的粗块直接不建**（同一块板不画两遍）：虎王 H 跳过 15 个、
  斐迪南跳过 5 个、M1 艾布拉姆斯跳过 23 个。
* **炮管改用外观模型**（`stats.preferBody = ["gun_barrel"]`）：`_dmg` 里的 `gun_barrel_dmg`
  是**损坏状态**的炮管 —— 虎王 H 实测比外观模型那根**短 0.58 m**（4.00 vs 4.58），
  炮口端是一撮散开的细三角（打坏后的炮口），3D 里看就是"又细又长一根扁条、末端散开"。
  改成从外观模型 LOD1 取整根（1458 三角、4.58 × 0.278 × 0.278 m，干净锥形 + 制退器环）。
  交叉验证：外观模型炮管的世界 bbox 到 x = **6.589**，正好等于 `<model>_collision`
  头部的 bbox 上界（6.589）—— 游戏自己的包围盒用的就是这根炮管。
  只在"外观模型里确实有同名炮管"时才让位；没有就仍用 `_dmg` 那根，不会丢炮管。
  （踩到的坑：替身只建几块板时，`meshopt` 索引流只解前缀，原来的"流必须读完"校验会误报，
  已改成 `partial=True` 的前缀解码；`build_mesh` 的 `need` 计算也改成跳过被过滤的 rigid。）

### 损毁状态（`state`）—— 为什么以前会看到"损坏后的模型"
WT 的 `_dmg` 里同一块板经常有**两套网格**，游戏里是**二选一**显示的：

```
ex_armor_l_02_dmg     完好（部件没坏时画这个）
ex_armor_l_02_dstr    destroyed（被打掉 / 烧毁后画这个）
```

以前的实现把两套都拼进同一个网格，于是"点到的很多是残骸"。现在按后缀分类
（`dynmodel.classify_node`）：`_dstr` / `_destroyed` / `_burn` / `_burned` / `_dead` / `_wreck`
→ `state: "destroyed"`；`_dmg` / 无后缀 → `state: "intact"`。

* **默认只显示完好状态**；勾「显示损毁部件」才画残骸。
* 默认藏起来的残骸 `material.visible = false`（不产生 draw call，不是"画了再藏"）。
* 一块板在 `_dmg` 里**只有残骸**时，用**外观模型里的同一块板**当完好替身（`standInFor`）：
  默认画替身、藏残骸；勾「显示损毁部件」时替身让位、画残骸 —— 任何时候一块板只画一份。
* 万一连外观模型都没有那块板（`onlyDestroyed = true`），仍然显示残骸，
  右侧面板与列表明确标 **「仅损毁模型可用」**，不会假装它是完好的。
  实测：T-34/41 的 5 块发动机散热格栅（`ex_engine_decor_01..05_dstr`）、
  M3 Lee 的 `ex_body_01_dstr` 就是这种情况。

实测（虎王 H）：`_dmg` 75 个节点里 **52 个是残骸** → 默认隐藏 52 个、默认视图 103 个子块全是完好状态。
斐迪南：15 个节点里 10 个残骸 —— 其中 6 块板用外观模型里的完好替身、4 块板本身就有完好网格，
所以这 10 个残骸全部默认隐藏、0 个"仅损毁可用"。

### 分层（`layer`）
四层，规则在 `meshsrv.classify_layer`（**有序**，第一条命中的为准；每个子块都带 `layerWhy`，
面板里直接显示"为什么这块算外部"）：

| layer | 含义 | 判定（按顺序） | 3D 里的画法 |
|---|---|---|---|
| `outer` | 外部 / 附加装甲 | 组名 `body_shields`；或名字以 `ex_` 开头 | **半透明可穿透**，默认 60%（滑杆 0.2~1.0） |
| `inner` | 内部装甲 / 内部模块 | `inner_armor`、`composite_armor_*`、`submodule`；组名属于内部件（ammo / crew / fuel_tanks / power_block / equipment_body_turret …）；名字是发动机 / 传动 / 散热器 / 电台 / 火控 / 炮闩 / 自动装弹机 / 炮塔驱动 / 乘员…；X 光模型里剩下的也算内部 | **更深**（质量色压暗 42%），不透明 |
| `hull` | 车体 / 炮塔主装甲 | `gun_trunnion`；`body_*` / `superstructure_*` / `hull` / `turret` / `mask` / `gun_mask` / `hatch` / `armor`；或组名 `hull`/`turret`/`mask`；`@root` / `bone_*` 车形粗块 | **实体**（按装甲质量上色） |
| `other` | 其它 | 以上都不命中（履带 / 负重轮 / 悬挂 / 炮管 / 外部挂件） | 实体，灰 |

* 左下角图例写着四层的颜色/线型（半透明 / 实体 / 深色 / 灰）以及"车体底图粗块""发动机"两条特例。
* `/api/mesh` 返回里每台车都带 `layers`（四层的中文/全名）和 `stats.layers`（每层部件数）、
  `stats.layerTriangles`（每层三角形数）。
* **斐迪南验证（`germ_panzerjager_tiger_p_ferdinand`）**：42 个子块 → 外部 20 / 车体 5 / 内部 0 / 其它 17
  （不开 X 光就已经分出 3 层）；勾「X 光内部模块」后 94 个子块 → 外部 20 / 车体 5 / **内部 52** / 其它 17，
  四层全有几何。虎王 H：不开 X 光 106/6/0/43，开 X 光 106/7/**94**/43。
* 诚实边界：`body_*` / `turret_*` / `gun_mask_*` 这些**主装甲板本身没有逐板网格**（在 `<model>_collision`
  里，见第 8 节），所以 3D 里车体这一层显示的是**车形粗块**；要逐板改主装甲请用「装甲」页签的表格。

### 筛选栏（装甲结构复杂时用）
```
[层]   外部 / 车体 / 内部 / 其它        多选按钮，点一下切换（aria-pressed 跟着变）
[部位] 车体 / 炮塔 / 炮盾 / 其它        多选；名字含 turret 且这台车有 turret 组才算炮塔，
                                        无炮塔的固定战斗室（斐迪南）归车体
[搜索] 部件名 / 中文注释 / DamageParts 名 / 层名 / 部位名    即时过滤（120 ms 防抖）
[只显示有装甲的]  跳过没有对应 DamageParts 的粗块与装饰块
[显示损毁部件]    勾上才画残骸（完好替身同时让位）
[X 光内部模块]    再解一份 _xray 模型（默认关；打开后体积明显变大）
[透明度]          0.2 ~ 1.0 滑杆，只影响外部装甲
```
* 被筛掉的子块 **`material.visible = false`** —— three.js 连 draw call 都不发（不是"画了再藏"）。
  ⚠ 但 three.js r160 的 `Mesh._computeIntersections` **不检查** `material.visible`，被隐藏的块
  照样会被射线打到，所以 `pick()` 里还有一道 `pickFromHits(..., k => state.vis[k] !== false)`
  的过滤 —— "筛掉的东西也点不到"是自己保证的，不是靠 three.js（有真 three.js 的无头测试盯着，见第 7 节）。
* 右侧列表（表格）跟着筛选走：筛掉的不会出现，行数/分层计数同步更新；3D 里点不到的也不会出现在列表里。
* 筛选状态在页签切换、换车后保留（`V3OPT`）。

### 高亮 / 轮廓 / 缩放（需求 3）
* **hover**：颜色变 **青蓝 `#0ea5e9`** + 暗青光晕 + **轮廓线 `#0369a1`**（原来用琥珀色，明度差不够）。
* **选中**：**红色轮廓线 `#ff3b30`**（`THREE.EdgesGeometry` + `LineBasicMaterial`，渲染顺序 20、
  `depthWrite=false`，半透明件上也看得清）+ 暗红光晕 + **闪一次（0.3 秒）**。
  轮廓线用 `EdgesGeometry`（thresholdAngle 22°）只抽这块板的棱，缓存在内存里（最多 64 份，LRU 丢弃）。
* 注：WebGL 下 `LineBasicMaterial.linewidth` 被 ANGLE 忽略（画出来永远 1 px）——
  所以靠"高对比色 + 深色轮廓 + 光晕"三件套保证看得清，不指望线宽。
* **双击缩放到该部件**：把相机放到这块板 bbox 外接球、保持当前视角方向，`near/far` 一起重算，
  所以缩得很近也不会被裁剪。

### 透明度（需求 4）
* 外部装甲默认 **0.60**（目标区间 0.55~0.65：能看见又不挡内部），滑杆 **0.2~1.0** 实时调，
  数值显示在滑杆右边（`60%`）。
* 半透明件在 **hover / 选中时自动提到 0.90**；鼠标移开自动回到滑杆值。
* 车体底图粗块固定 **26% 灰蓝**（它只是车形参考，不参与装甲编辑，也不吃滑杆）。

### 发动机（需求 6，几何来自 `_xray`）
**`_dmg` 里没有发动机几何** —— 实测 11 台（虎王 H、斐迪南、T-34/41、M1 艾布拉姆斯、豹 2A4、
虎 E、PzH 2000、9A35M、IS-2/44、M18 Hellcat、M3 Lee）**全都是 0 个 engine 节点**；
发动机只在 `<model>_xray` 里（节点名 `engine_xray`，用 `_xray_skeleton` 摆位）。所以：
* 页面会明确写："该车 `_dmg` 不含发动机网格（已核实 N 个 `_dmg` 部件全无 engine*）"，
  不会硬造几何。
* 勾 **X 光内部模块** 后，`engine_xray` 用**橙色**渲染；点它右侧出现 **马力 / maxRPM 输入框**，
  走现有的 `{kind:'engine'}` 写入通道（`VehiclePhys/engine/horsePowers|maxRPM`，实测生效），
  改完照样「应用改动 → 保存并安装」。
* 万一某台车 `_xray` 骨架里也没有 `engine`，面板直接说"`_dmg` 与 `_xray` 都不含发动机网格"。
* 判断发动机**不需要**解 X 光模型：`<model>_xray_skeleton`（25~36 KB）里就有全部节点名，
  服务端只解这个骨架就能回答"有没有发动机"。

### dynModel 解码做了什么（`dynmodel.py`）
对照 `_wt/ref/wt-formats_dynmodel.rs` 1:1 移植，格式细节写在该文件顶部注释里：
* 资源头 → 顶点块（打包块 = `u32 块长` + Oodle/zstd 压缩体，头部长度 = `vertexWord & 0x3FFF_FFFF`）
* 缓冲表：`顶点数 / w1 / w2 / flags / 声明偏移 / 声明条数`，`stride = w1 & 0xFF`，
  `flags & 0x200` 表示索引是 **meshopt** 打包流（`meshopt_encodeIndexSequence`，纯 Python 解码）
* 通道：`POSITION=SHORT4N`（`i16/32767 × posScale + posOffset`）、`NORMAL=E3DCOLOR`（BGRA→xyz）、
  `TEXCOORD=SHORT2`（单位 1/4096）
* 每个 LOD 的 scene → rigid 部件（32 字节记录：`u64 meshSize / 16 字节球 / u32 nodeId`）→
  ShaderMesh → elem（48 字节：`u64 材质 / u64 顶点缓冲 / u32 firstIndex / triangles / baseVertex`）
* **rigid 部件的顶点是部件局部坐标**，必须再乘骨架节点的世界矩阵才能摆到车上
  （`_dmg_skeleton` 的 160 字节节点记录，`+0x40` 就是 `wtm`）——不做这步所有部件会堆在原点。
* 每个子块额外带 `state / suffix / base`（见上面的损毁状态一节）；
  `build_mesh(..., skip_bases=)` / `only_bases=` 用来剔掉重复粗块、单独建完好替身。

### 顶点块里的 Oodle（`oodle.py`，**可选依赖**）
dynModel 的顶点块不是 zstd，是 RAD **Oodle** 流（虎王 H 实测块头 `8C 0C` →
低 4 位 `0xC` 合规、类型 12 = **Leviathan**、无校验和）。Oodle 闭源，Python 没有实现，
所以调 Dagor 官方 `daKernel-dev.dll` 的导出函数（序号 574）解压。
* DLL 放在 `WTModTool/daKernel-dev.dll` 即可（来自社区工具 Dagor-Asset-Explorer 的 `lib/`）；
  也可以用环境变量 `WT_DAKERNEL` 指定路径。
* **没有这个 DLL 时会退化**：`/api/mesh` 返回 HTTP 422 + 一句人话错误
  （带 Oodle 块头分析和缺什么），页面显示红色提示，不会崩、不会卡住。

### 部件名怎么对上 DamageParts
模型节点名和部件表的后缀不一样，换算规则（`meshsrv.part_key`）：
`ex_armor_l_01_dmg` / `ex_armor_l_01_dstr` / `ex_armor_l_01_xray` → `ex_armor_l_01_dm`（部件表里的名字）。
所以**同一块板的三种状态都指向同一个 DamageParts 部件**，改哪一份都是改同一个值。
`ex_armor_l_01`（外观模型里的完好替身）也对到 `ex_armor_l_01_dm`，点替身同样能改这块板的装甲。

## 5. API（端口 8850，全部 JSON）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/status` | 就绪状态、载具数、分类进度、待写成员、上次装机结果、游戏/其它 python 进程检测 |
| GET | `/api/units` | 载具索引 `[{id,name,kind,country,cls}]` |
| GET | `/api/tank/<unit>` | **装甲页数据**：`tree`（hull/turret/mask/其它）、`groups`（含组默认值/是否内部件）、`parts`（385 个部件的 thickness/quality/class/max/继承标记/位置组/非装甲标记）、`engine`、`turret`、`stats`、`wpcostKey` |
| GET | `/api/ammo/<unit>` | **弹药页数据**：`weapons[]`（炮文件、挂点、weapon 统计、`belts[]`）、每条弹链的 `bullets[]`（含 `shatter.segments` / `hitpower` / `kinetic` / `bulletCount`）、`mods`（wpcost 的 ammoCount/maxCount）、`weaponPresets` |
| GET | `/api/air/<unit>` | **飞机页数据**：`armor.groups[]`（DamageParts 分组 = 材质类 + 部件 hp/伤害倍率/防火HP + 材质库字段）、`aero`（安定面/舵面系数）、`stats`、`docs` |
| POST | `/api/save` | **批量改动**（见下），只进内存；带 `"install": true` 可保存后立刻装机 |
| POST | `/api/install` | 装机（预检 → 打包 → digest → 备份 → 双写 → 清单 → 七项完整性） |
| GET | `/api/backups` | 列出 `work/_before-*` 备份 |
| POST | `/api/restore` | `{"dir": "<备份目录>"}` 回滚 |
| POST | `/api/reload` | 丢弃内存改动、重新打开容器 |
| GET | `/api/mesh/<unit>` | **3D 装甲视图数据**（见第 4.5 节）：按需解码这一台的 dynModel，返回 `{vertices[], indices[], submeshes[{name,cn,part,group,layer,layerLabel,layerWhy,bucket,state,standInFor,onlyDestroyed,hiddenByDefault,engine,armor,start,count,bbox}], layers, buckets, bbox, stats, warnings}`。**只在内存 LRU 缓存 4 份，不落盘** |
| GET | `/api/mesh/<unit>?xray=1` | 同上，再加 `<model>_xray` 的内部模块/发动机（`xray=true`，体积约翻 1~2 倍） |
| GET | `/api/meshinfo` | 当前 3D 网格缓存里有哪几份（`{max:4, units:["<unit>","<unit>|xray",...]}`） |
| GET | `/vendor/<file>` | three.js 与 `viewer3d.js`（本地文件，离线可用；白名单，拒绝目录穿越） |

### `/api/save` 的改动类型

```jsonc
{"changes": [
  // 单部件装甲（只原地改叶子）
  {"kind":"armor","unit":"germ_pzkpfw_vi_ausf_b_tiger_iih",
   "items":[{"group":"hull","name":"body_front_dm","thickness":150,"quality":20}]},
  // 组默认值
  {"kind":"armor_group","unit":"...","group":"body_shields","thickness":5,"quality":2},
  // 按位置批量（field 默认 armorQuality）
  {"kind":"armor_batch","unit":"...","zones":{"front":20,"side":12,"top":8,"bottom":4},
   "skipNonArmor":true,"writeGroupDefaults":false,"field":"armorQuality"},
  // 动力 / 炮塔
  {"kind":"engine","unit":"...","horsePowers":5500,"maxRPM":2500},
  {"kind":"turret","unit":"...","speedYaw":60,"speedPitch":20},
  // 一发弹（fields / shatter / hitpower / kinetic 都可省）
  {"kind":"bullet","blk":"gamedata/weapons/...blk","belt":"35mm_kda_HE","index":0,
   "fields":{"explosiveMass":0.5,"mass":0.6,"bulletCount":200},
   "shatter":{"countPortion":4.5,"useRealShatters":true,
              "segments":[{"countPortion":0.2,"penetrationScale":1.5}]},
   "hitpower":[["HitPower0m",[2,400]]],
   "kinetic":{"demarrePenetrationK":0.99}},
  // 整条弹链按倍数
  {"kind":"bullet_mult","blk":"...","belt":"35mm_kda_HE",
   "explosiveMassFactor":2,"massFactor":1,"countPortionFactor":1,"hitpowerFactor":1},
  // 弹夹 / 备弹 / 武器弹数
  {"kind":"belt_mag","blk":"...","belt":"35mm_kda_HE","bulletCount":200,"bulletsCartridge":800},
  {"kind":"ammo_count","unit":"...","mod":"35mm_kda_HE","ammoCount":800,"maxCount":10},
  {"kind":"weapon_mag","blk":"...","bullets":800,"bulletsCartridge":800},
  {"kind":"sum_weapons","unit":"...","preset":"...","weaponmask":11,"sum_weapons":{"gun":2}},
  // 新增弹种
  {"kind":"new_bullet","blk":"...","unit":"...","source":"35mm_gepard_APFSDS",
   "newId":"35mm_gepard_APFSDS_user","label":"自定穿甲弹","short":"自定AP",
   "bulletCount":160,"addToBelt":"35mm_kda_APDS","register":false},
  // 单发复制（飞机机炮）：给 fromIndex 就是只复制这一发
  {"kind":"new_bullet","blk":"...","source":"mk_108_fighter_universal","fromIndex":0,
   "newId":"30mm_he_user","label":"自定榴弹","bulletCount":90}
]}
```

---

## 6. 血泪规则（已固化进 `wtlib.py` 顶部注释与代码）

1. **只原地改叶子节点**：`node[Name.of("k")] = [Float(v)]`。
   绝不"把父节点取出来改完再赋回"——`serialize_fat` 会**静默截断整个 blk**
   （实测 `char/shop.blk` 2,930 条 → 709 条）。
2. **新增块节点必须 `copy.deepcopy` 真实存在的同类节点**；裸 `{}` 序列化不报错、
   内存回读正常、digest 也过，但打包后被**静默丢弃** → "文件里有、游戏里没有"。
   （只补"标量叶子"如 `armorThickness` 可以直接 `set_float`。）
3. **`bullet` 必须是列表**；同一父节点下的重名键（`Weapon`×N、`bullet`×N、`segment`×5）
   在 blk 里就是 list，赋成 dict 会把该段清空。
4. **改包前不要有别的 python 在跑**（别的脚本会删共享 work 目录 → build 中途 `FileNotFoundError`）。
   本工具因此用**独立工作目录** `E:\DSH\_wt\.wttool-<tag>-<pid>-<时间戳>`，绝不用 `work/_bigmod`。
5. **装机顺序固定**：build → digest 自检 → 备份 → 双写（aces 还要写 `client-base`）→
   清单 SHA256 → 七项完整性。任何一步失败都**不碰客户端文件**（先在工作目录里验完）。
6. **p2 字段**（`p2 = a, b`）读出来是 `Float2/Int2` 元组，回写必须 `type(cur).of((a,b))`。
7. `useRealShatters` 是 `Bool`（int 子类），不要用 Float 写。
8. **清单键名大小写不能重复**：`acesSHA256` / `charSHA256` / `resourceBase.baseAcesSHA256`；
   同时存在 `baseAcesSha256` 会让 `ConvertFrom-Json` 报重复键，完整性脚本直接崩。
   本工具写清单时会自动删掉大小写重复的旧键。
9. 装机时 Windows 上文件被占用会失败：**先关掉所有容器句柄再覆盖**，装完重新打开。
10. 游戏运行时 `aces.vromfs.bin` 被锁 → 装机前预检 `aces.exe`，在跑就直接拒绝。

---

## 7. 自测记录（真实数据，2026-11-29）

### 读取（`/api/tank`）
`germ_pzkpfw_vi_ausf_b_tiger_iih`（虎王 H）：
- 部件 **385** 个 / **18** 个分组；核心装甲件 **46** 个（默认过滤后）
- 位置分组：正面 8 / 侧面 11 / 顶部 3 / 底部 2
- 分组（部分）：`hull 14`、`turret 7`、`mask 4`、`optics 11`、`cannon_breech 8`、
  `body_shields 14`、`chassis 23`、`ammo 205`（内部件）、`crew 23`、`fuel_tanks 16`…
- 实例：`hull/body_front_dm thickness=100 quality=20`、
  `hull/turret_02_front_dm thickness=150 quality=20 class=CHA_tank max=220`、
  `mask/gun_mask_dm thickness=120 quality=20 class=CHA_tank`
- 发动机 `horsePowers=5500`、炮塔 `speedYaw=19 / speedPitch=4`（用户既有改装，装机后确认未被破坏）

### 读取（`/api/ammo`）
`germ_flakpz_1a2_Gepard`（猎豹 1A2）：
- 3 门武器：`35mm_oerlikon_kda_user_cannon`（挂点 ×2）、`70mm_fim_92e_stinger_launcher_user_cannon`、`dummy_weapon`
- 7 条弹链，`bulletCount` 与 wpcost 备弹都能读出：
  `35mm_gepard_APFSDS` / `AHEAD` / `DM53` / `TIME_FRAG`：各 4 发 × `bulletCount 160` = **640**，
  `mod.ammoCount=640 / maxCount=10`；`35mm_kda_HE`（4 发）`bulletsCartridge=320`、`APHEI` 320、`APDS` 20
- 单发示例：`#0 he_i_t 35_228mm_he_i_t expl=0.12 mass=0.55 countPortion=2.5 segments=3 hitpower=3`
- 飞机示例 `me-262a-1a`：`cannonMK108.blk`，弹链 `mk_108_fighter_universal` 等，装药 10 / 破片 400

### 写入 + 真实装机 + 回滚（已实际跑通）
1. `/api/save` 改 `hull/body_front_dm.armorQuality 20 → 20.5`；
2. `/api/install`：**206 秒**，26,343 个成员 digest 自检通过，备份
   `work/_before-selftest-20261129-195507/`，双写 `client/` + `client-base/`，
   清单 `acesSHA256=aea726d1…`，**七项完整性 7/7 [OK]**；
3. 装机后回读：`quality=20.5`，马力 5500、炮塔 19/4、猎豹 640、me-262 装药 10/破片 400 全部保持；
4. `/api/restore` 回滚到备份：**aces 恢复成装机前的字节**
   （`6d9f67fb…` 三个位置一致），`quality=20.0`，完整性 **7/7 [OK]**。

另附：装机流水线在容器副本上做过全流程自测（build → digest → 备份 → 双写 → 清单 → 完整性解析，
23 秒全绿，三个容器改动回读全部命中，manifest 无大小写重复键）。

### 命令行自测
```
F:\WarThunderOffline\runtime\python\python.exe wtlib.py read germ_pzkpfw_vi_ausf_b_tiger_iih
F:\WarThunderOffline\runtime\python\python.exe wtlib.py ammo germ_flakpz_1a2_Gepard
F:\WarThunderOffline\runtime\python\python.exe wtlib.py digest        # 只解包/重打包/摘要比对
F:\WarThunderOffline\runtime\python\python.exe wtlib.py backups       # 列备份
F:\WarThunderOffline\runtime\python\python.exe wtlib.py restore <备份目录>
```

### HTTP 自测脚本
服务起着的时候跑 `selftest_api.py`（只动内存，最后自动 `/api/reload` 丢弃，不写盘不装机）：
```
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_api.py
```
输出同时写入 `selftest_api.txt`。它会跑：读装甲 → 读弹药 → 单件/批量改装甲 → 单发弹全字段 →
弹夹/备弹 → 新增弹种（section 与单发两条路径）→ 每步都回读验证。

### 3D 网格自测（`selftest_mesh.py`）
服务起着的时候（不加 `--direct` 就走 HTTP）。**默认一次验虎王 H + 斐迪南两台**：
```
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_mesh.py
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_mesh.py --xray           # 连 X 光内部模块一起验
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_mesh.py us_m1_abrams    # 只看一台
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_mesh.py --direct ussr_t_34_1941
```
它打印顶点/索引/三角形/子块数/bbox/命中率/**按 layer 的部件数**/**残骸数量**，并逐条检查：
索引无越界 + 子块区间首尾相接铺满索引 + 每个子块都有合法 `layer`/`bucket`（且分层计数加起来等于子块数）
+ "有完好版的残骸必须默认藏起来、被藏的必须是残骸" + 至少两层有几何（能分层看）。
全部通过才 exit 0。

**虎王 H（`germ_pzkpfw_vi_ausf_b_tiger_iih`）实测（本轮，2026-12）：**

| 项 | 不开 X 光（默认） | 开 X 光（`?xray=1`） |
|---|---|---|
| 伤害模型 | `pzkpfw_VI_ausf_B_tiger_h_dmg` **LOD1** | 同左 |
| 车身底图 | `pzkpfw_VI_ausf_B_tiger_h` **LOD2**（跳过 15 个重复粗块，替身取 LOD1） | 同左 |
| X 光模型 | — | `pzkpfw_VI_ausf_B_tiger_h_xray` **LOD0** |
| 骨架 | `..._dmg_skeleton`（181 节点） | + `..._xray_skeleton`（199 节点） |
| 顶点 / 索引 / 三角形 | 56,206 / 145,578 / **48,526** | 120,596 / 343,593 / **114,531** |
| 子块 | **155**（可点选 75 + 底图 48 + 完好替身 32） | **250**（再 + X 光 95） |
| 分层 外部/车体/内部/其它 | **106 / 6 / 0 / 43** | **106 / 7 / 94 / 43** |
| 残骸 | 52 个（全部默认隐藏，0 个"仅损毁可用"） | 同左 |
| bbox | (−3.52, 0.00, −2.07) … (6.01, 3.30, 1.98) → **9.53 × 3.30 × 4.05 m**（虎王 II 实车 10.28 × 3.09 × 3.75）| 同左 |
| 命中 DamageParts | **71 / 155（46%）**（其中 33 个是不同部件） | 161 / 250 |
| 发动机 | `_dmg` 无 → 面板写明，指路 X 光 | `engine_xray` 橙色，可改马力 |
| 解码耗时 | 457 ms（含 Oodle 解压 712 KB 顶点块）；命中缓存 2 ms | 600 ms |
| JSON | 4.30 MB | 9.49 MB |

**斐迪南（`germ_panzerjager_tiger_p_ferdinand`）实测（本轮，同一套代码）：**

| 项 | 不开 X 光 | 开 X 光 |
|---|---|---|
| 顶点 / 索引 / 三角形 | 13,450 / 33,624 / **11,208** | 38,703 / 125,805 / **41,935** |
| 子块 | **42**（可点选 15 + 底图 27 + 替身 6） | **94** |
| 分层 外部/车体/内部/其它 | **20 / 5 / 0 / 17**（已分出 3 层） | **20 / 5 / 52 / 17**（四层全有） |
| 残骸 | 10 个，全部默认隐藏 | 同左 |
| 命中 DamageParts | 27 / 42 | 78 / 94 |
| 解码耗时 / JSON | 147 ms / 1.00 MB | 222 ms / 2.87 MB |

（斐迪南的固定战斗室没有 `turret` 组，所以名字里的 `turret_*` 归"车体"而不是"炮塔"，
这是 `classify_bucket` 里有 `has_turret_group` 判断的原因。）

其它载具（同一套代码，未做任何针对性适配，`2026-12 本轮`实测）：

| 单位 | 三角形 | 子块 | 命中 | 外部/车体/内部/其它 | 残骸(默认藏) | 耗时 |
|---|---|---|---|---|---|---|
| ussr_t_34_1941 | 12,899 | 72 | 21 | 40/5/0/27 | 21(16) | 91 ms |
| us_m1_abrams | 12,554 | 83 | 51 | 51/11/0/21 | 23(23) | 126 ms |
| germ_leopard_2a4 | 39,253 | 105 | 58 | 76/8/0/21 | 38(38) | 245 ms |
| germ_pzkpfw_vi_ausf_e_tiger | 19,044 | 125 | 61 | 98/4/0/23 | 45(45) | 135 ms |
| germ_pzh_2000 | 86,301 | 221 | 139 | 196/4/0/21 | 95(95) | 494 ms |
| us_m3_lee | 8,177 | 46 | 31 | 20/6/0/20 | 8(7) | 73 ms |

（T-34 有 5 个、M3 Lee 有 1 个"仅损毁模型可用"的残骸 —— 这些板在 `_dmg` 里只有 `_dstr`、
外观模型里也没有，所以照样显示并标注。其余载具的残骸全部默认隐藏。）

### 前端自测（`selftest_js.py`，不需要浏览器）
```
F:\WarThunderOffline\runtime\python\python.exe E:\DSH\_wt\WTModTool\selftest_js.py
```
五件事，全过才 exit 0：
1. **语法**：把 `web/index.html` 里的内联脚本 + `web/vendor/viewer3d.js` 抠出来逐个 `node --check`
   （等价于浏览器解析；importmap 那段是 JSON，跳过）。
2. **纯函数**（在 node 里真的 import `viewer3d.js`，用打桩的 three.js，不开 WebGL）：
   `qualityColor` 的蓝→绿→红映射；透明度常量（默认 0.60 / hover-选中 0.9 / 滑杆 0.2~1.0）；
   `visibleByRules` 的筛选规则（层、部位、搜索、只显示有装甲的、残骸、完好替身、车体底图）；
   `window.WT3D` 暴露的 23 个方法齐不齐。
3. **几何（用真 `web/vendor/three.module.js`，不开 WebGL）**：造三个盒子当子块，
   打射线验 `faceIndex → 子块` 的映射在"多材质 + groups"下对不对、`pickFromHits` 会不会漏掉
   被筛掉的块（three.js 自己不查 `material.visible`，这条是回归测试）；
   再用 `EdgesGeometry` 抽一块的轮廓，验"顶点全在该子块 bbox 内、没把整块网格的边都算进来"。
4. **UI 冒烟（真源码 + 假 DOM）**：把 `index.html` 里 3D 页的 11 个渲染函数原样抠出来，
   喂一份覆盖"完好 / 残骸 / 仅损毁 / 替身 / 无装甲粗块 / 发动机"六种分支的假数据，跑一遍
   `v3Shell() / v3List() / v3Panel()`，检查：筛选栏与图例的默认值、表格跟着筛选走、
   六种状态标注对不对、发动机面板有没有马力输入、输出里没有 `undefined`/`NaN`。
5. **UI 结构**：页面里该有的控件/标记在不在（筛选栏、四层 chip、四部位 chip、搜索框、四个开关、
   透明度滑杆、三个按钮、四层图例、面板的"所属层/所属部位/仅损毁模型可用"、发动机马力输入、
   列表的残骸/替身标记、`EdgesGeometry` 轮廓、hover 青蓝、0.3 s 闪烁、`button:focus-visible`）——共 29 项。

`node` 找不到时脚本会打印找过的路径并以 1 退出（不在 PATH 里就设 `WT_NODE=<node.exe 路径>`）。

其它：
```
python check_contrast.py               # 29 条「背景/文字」配对规则，全部通过
curl http://127.0.0.1:8850/            # 含 data-t="mesh" / importmap / viewer3d.js（约 75 KB）
curl http://127.0.0.1:8850/vendor/three.module.js   # 200, 1.28 MB
```

## 8. 已知边界

- `*_dmg` / `*_xray` GRP2 资源里的**顶点块**是 Oodle（Leviathan）压缩，
  需要 `daKernel-dev.dll` 才能解（见 4.5 节）；缺 DLL 时 `/api/mesh` 报 422，装甲页不受影响。
- **装甲板级的命中几何还没解出来**：`<model>_collision`（GRP 里 classId `0xace50000`，
  资源级 zstd，虎王 H 解压后 240,565 字节）就是游戏里"哪块板在哪"的命中模型。
  本轮把能查的都查干净了，结论是**几何是位打包（bit-packed）的**，没有明文顶点表：

  | 查的什么 | 结果 |
  |---|---|
  | 部件名 | 末尾 `0x39e46` 起 **3439 字节 = 198 个 NUL 分隔的 `_dm` 名**（`fuel_tank_l_03_dm` … `turret_01_front_dm` / `composite_armor_hull_01_dm`） |
  | 头部 | `u32 198 / 198` @0x40、`3439`（名字区长度）@0x64、`{f32 ×6}` @0x20 = bbox **min(-3.410, -0.008, -1.889) / max(6.589, 3.264, 1.889)**（正好是外观模型的包围盒，含 6.589 的炮口） |
  | 明文 f32 顶点 | 严格判据下"落在 bbox 内"的 f32 三元组 18,524 个，但**按 12 字节步长连成 ≥6 个顶点的连续段 = 0 段** → 全是随机字节碰巧像坐标 |
  | 明文 u16 索引 | 最长"连续递增 u16"只有 **4 字节** → 没有索引表 |
  | 每部件记录表 | 扫了 stride 8/12/16/20/24/28/32/36/40/48/56/64 × 前 0x2000 字节，找不到 198 条字段单调的记录 |
  | 实际内容 | 0x70 起是重复的 8 字节记录 `{u32 200964|463108, f32 1.0|1.0015}`，几何区 20.5% 是 0 字节、其余高熵位流 —— 典型的 Dagor bit-pack（float8/24 一类） |

  要解它得先找到/逆出 Dagor 的 bit-pack 解码器（引擎源码级的东西），**这一轮没解出来**。
- **另外两条路也验过了，都不含逐板几何**：
  * `<model>_xray`（虎王 H 250 KB，95 个节点）：**只有内部模块** —— 48 个 `ammo_*_xray`、
    乘员 5、`engine/transmission/radiator_l/r/radio_station/electronic_equipment/power_system/
    fire_control_system`、`cannon_breech`、`autoloader`、`drive_turret_h/v`、`optic_gun`、
    `gun_trunnion`、`composite_armor_hull_01..05`、`composite_armor_turret_01`、`gun_barrel_01/03`。
    **没有 `body_front` / `superstructure_front` / `turret_02_front` / `gun_mask` 这类逐板名字**。
  * `<model>_dm_skeleton`（53,904 字节，303 个节点）：节点名**就是** DamageParts 的部件名
    （虎王 H 167 个对得上，含 `body_front_dm` / `gun_mask_dm`），但**主装甲板的节点矩阵全是同一个**
    （平移 -0.168, 1.618, 0.000 = 车体原点），只有弹药/乘员/油箱那些有各自的坐标；
    节点记录里也只有 `tm/wtm + 名字`，**没有尺寸/包围盒**（basis 长度全部 = 1.000，没有 scale）。
    所以它给不出逐板的形状。
  替代方案：3D 里车体首上/炮塔正面这些板**按骨骼分组整块显示**（`@root` / `bone_turret` /
  `bone_gun`），点击时面板会说明"这是外观模型粗块，没有对应装甲部件"；
  改这些板请用「装甲」页签的表格（那里 385 个部件全都在，改的是真正生效的值）。
- **`layer` / `bucket` 是"按名字 + 组名"的规则分类，不是游戏数据里的字段**。规则表写在
  `meshsrv.classify_layer` / `classify_bucket` 顶部注释里，每个子块都带 `layerWhy` / `bucketWhy`
  说明命中了哪条。遇到名字很怪的部件它会落到 `other`（面板会显示"没命中任何层规则，归其它"）。
  想要更准，唯一的办法还是解出 `_collision` 的逐板几何。
- **`_dmg` 里没有发动机几何**（实测 11 台全是 0 个 `engine` 节点）。想要发动机必须解 `_xray`；
  3D 页的「X 光内部模块」勾上才会解，那一份大约把 JSON 体积翻 1~2 倍（虎王 H 4.3 → 9.5 MB）。
- `_dmg` 模型只包含**可脱离的部件**（附加装甲 `ex_armor_*`、装饰件、履带、负重轮、炮管…），
  车体/炮塔主装甲板本来就不在 dynModel 里 —— 这不是解码不全，是 WT 的资源分工如此
  （已用 11 台不同载具验证：T-34 / M1 艾布拉姆斯 / 虎 E / 豹 2A4 / PzH 2000 / IS-2 都是这个规律）。
- 有些单位在 `res/tanks` 下没有同名/同基名的 `.grp`（例如 `ussr_is_2_1943` 只有
  `ussr_is_2_1944.grp`），`/api/mesh` 会返回 422 并写明"找不到 X 对应的 grp"。
- 装甲"真实板厚"仍不在 `DamageParts` 里：能改的是 **`armorQuality`（抗穿系数，实测生效）**
  与 `armorThickness`（只影响显示）。
- 新增弹种若**不勾"注册到弹药列表"**，它只会作为"弹链里的一发"生效（或通过并入弹链生效），
  不会出现在游戏的弹药选择里；`data/modification-catalog.json` 没有同步生成，
  后端补给/购买流程是否认得新条目未验证。

