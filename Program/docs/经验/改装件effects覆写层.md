# 改装件 effects 覆写层（"只改表层"的真相）— 2026-12-12

> **核心发现**：游戏在"载具 blk 顶层字段"之上，还有一层 **改装件 `modifications/<mod>/effects/` 快照**。改装件**启用**时，effects 里的字段会**覆盖**顶层同路径字段。工具以前只改顶层 → 用户看到"改了没生效/只改表层"。

## 一、层级模型（从下到上）

```
游戏最终值 = 载具 blk 顶层字段
             ↑ 被 已启用改装件 effects 覆盖（modifications/<mod>/effects/<同路径>）
             ↑ 被 炮文件/武器 blk 覆盖（某些字段，如装填时间）
             ↑ 被 fm blk（气动）/ wpcost（补给口径）/ sensor blk（雷达参数）影响
```

**实测（虎王 II H）**：
- `commonWeapons/Weapon[0].shotFreq` = 0.1334（载具 blk，**游戏真读**）；炮文件 `88mm_Kwk43_user_cannon.shotFreq` = 500（**量纲完全不同，只写这里必无效**）；
- `modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[0]` 有 **35 个叶子**：`bullets=70 / shotFreq=0.1334 / speedYaw / speedPitch / fireConeAngle / limits / limitsTable / recoil* / accuracy* / err* / turret bones / ammoStowages` 等；
- **66 / 129 台坦克**的 smoke effects 覆写了这些字段 → 改顶层后立刻被盖回。

## 二、装填时间为什么失效（典型坑）

- 工具 `_kind_weapon_reload` 原来只写**炮文件** `shotFreq`；
- 但游戏读**载具 blk** `commonWeapons/Weapon[trigger].shotFreq`（虎王原厂就有）；
- 还有 smoke effects 里一份 `shotFreq=0.1334`；
- ⇒ 修法：**三写**（载具 blk 顶层 + 炮文件 + effects）并走 `write_with_effects`。
- 对照：虎 E / T-34-85 / IS-2 载具 blk **没有** `Weapon.shotFreq`（只读炮文件），所以它们改装填一直生效——只有"载具自带 shotFreq"的车失效。

## 三、雷达"被覆盖"的真相

- 不是烟雾弹（smoke effects 没有 sensor 字段）；
- 是 **`modifications/modern_tank_laser_rangefinder/effects`**（启用时）：`sensors/sensor/blk=LaserBeamRidingSensor.blk` + rangefinder 参数 → 顶层 sensors 被换成激光传感器，SR/FR 雷达"消失"；
- 且虎王顶层 `sensors` 还残留 **猎豹雷达**（`de_gepard_sr/fr.blk`）——以前 `devices._inj_radar` 整段 deepcopy 母体 sensors 的锅；
- 热成像同理：`night_vision_system/effects/nightVision/*` 覆盖 resolution/noiseFactor。

## 四、通用解决方案（已实现 `write_with_effects`）

```
effective(path)            → 套用已启用 effects 后的生效值
overrides_of(path)         → 该路径被哪些改装件覆写（mod/value/enabled）
write_with_effects(path, value, drop=False, must=True)
                           → 写顶层 + 同步 effects（drop=True 删覆写）
                           → 顶层命中 0 目标时 must=True 报错（拒绝静默只写炮文件）
```

- 路径带选择器：`commonWeapons/Weapon{trigger}/field`、`sensors/sensor{blk}`、`nightVision/...`、标量全路径；
- 已接：`vehicle_bullets`、`weapon_reload`、`turret`（speedYaw/speedPitch/bullets）、`weapon_pitch`（limits/limitsTable）；
- UI：显示「界面值 vs **生效值**」+ 红色「被 <改装件> 覆盖」+ 「删除改装件覆写」复选框 + 顶部"本车有 N 个改装件会覆盖此页字段"横幅；
- 同理：`sensors_restore`（恢复原车 sensors，清掉注入的残留雷达）。

## 五、踩坑清单

1. **改 unit 字段前先想 effects**：66/129 台坦克的 smoke effects 有完整 Weapon 快照，改 speedYaw/limits/shotFreq/bullets 必须同步 effects。
2. **装填时间读载具 blk 的 shotFreq**（不是炮文件）；量纲：载具 blk 是"发/秒"（0.1334 ≈ 7.5 秒/发），炮文件是另一套。
3. **雷达不要整段替换 sensors**：按 sensor 条目合并（双雷达车换型会吞另一部）；`_remove_sensors_of_type` 只删本机该类型那一个。
4. **顶层与 effects 恰好相等时是"定时炸弹"**：看着没事，一改就事故——审计时要主动检查 effects 是否存在。
5. **"空写成功"要报错**：字段名不匹配时 `if not wrote: raise`，别 ok:true 还让容器进 dirty。
6. 双存储语义：`Weapon.bullets`（总携弹上限）vs `ammoStowages`（首发弹架）vs `wpcost maxCount`（补给口径）——三者不同，别混。

## 补记（2026-12-14，fix272/16e981c）：新建 effects 载体必须是 DictSection
- `_sync_stabilizer_to_effects` 新建 `modifications/tank_stabilizer_system_mod` 时写的是普通 Python dict `modblock={...}` → `serialize_fat` 只认 `DictSection`/`Parameter`，普通 dict/裸 bool 被静默丢弃 → 内存正常、打包后整个块消失；装机往返校验报 57 处 `('dict',None)`。
- 修：`wtlib.mk_section(obj)` 递归转 `DictSection`+`Parameter`；稳定器 effects 载体、自选雷达 sensors、`config/modifications.blk` 全局 `tank_stabilizer_system_mod` 定义（含 `[W.Bool(True)]`）、wpcost 兜底 `node={}`、wpcost 全局定义都用它。
- 规则：所有「新建块」(`tree[key]=[{...}]`、`mods[key]=[{...}]`、`apply_block(create=lambda: [{...}])`) 必须 `W.mk_section(...)` 或 deepcopy 真实块。详见 `序列化与块类型.md`。

## 补记 fix280（2026-12-15，commit 873b1ee）：稳定器 effects 覆写整把武器 → 鼬鼠变单发
- 用户反馈：装完工具后「鼬鼠变成单发的了」。
- 根因：`_sync_stabilizer_to_effects` 给没有 effects 副本的老车新建 `tank_stabilizer_system_mod` 时，`wep = deepcopy(donor_weapon)` 抄的是 **M1A2T 的 effects Weapon 整块**（含 `shotFreq=0.2`、`bullets=42`、`ChainfireTime=0`、`salvoAmount`、`DelayAfterShoot=5`、`turret/limitsTable`…）→ effects 覆写把鼬鼠 20mm 自动炮（`bullets=400`、`salvoAmount=100`）整把盖成 0.2 发/秒 = 单发。
- 修：effects 里的稳定器覆写改成**最小 Weapon**：只带 `trigger` + `blk`（目标自己的）+ `gunStabilizer`（donor 的）；新建与修复都走 `_stab_min_weapon`；`_stab_effects_polluted()` 识别旧版专用改装件 effects Weapon 含非白名单字段 → `equipped('stabilizer')=False`、detail「已装但 effects 覆写带了整把武器参数（会变单发/弹药数）→ 重新勾选稳定器可修复」→ 重新勾选触发 `_sync_stabilizer_to_effects` 把旧块换回最小覆写。
- 实测：当前装机 Wiesel stabilizer 判未装（polluted=True）→ `_inj_stabilizer` 后 effects Weapon keys=`trigger/gunStabilizer/blk`，top Weapon 的 `bullets=400/salvoAmount=100/ChainfireTime=0/DelayAfterShoot=5` 不再被盖，roundtrip 0；原生带 smoke 效果的车不受影响（只对专用 `tank_stabilizer_system_mod` 做最小化）。

## 补记 fix282（2026-12-15，commit 14cdd44）：稳定器 effects 不能只写 3 键"最小覆写"，要写**目标顶层整把武器完整快照**
- 起因（用户）：鼬鼠「变成单发」+「装填速度 8.0s / 仰角是什么鬼」。查 F:（0:31 装机）：`tank_stabilizer_system_mod/effects/commonWeapons/Weapon` 仍是 **M1A2T 的 31 键快照**（`shotFreq=0.2`、`bullets=42`、`limits pitch(-10,20)`、`limitsTable`、`speedYaw=40/speedPitch=24`、`recoilOffset=0.5`、**7 个 AA 字段全缺**），且 `admin123订单` 存档里该改装件**启用中** → 这些字段在游戏里覆盖顶层：备弹 42、单发（炮文件 shotFreq 17.166 被 0.2 盖）、仰角 -10~20（顶层 -10~45）、转速 40/24（顶层 60/60）、后坐 0.5（顶层 0.02）。顶层 `targetMsl/targetPriority/AttackShellMaxRadius/forestallTime/shellGroundRangeMax/targetPriorityDefault/Min` 是后加的，没进 effects 快照 → 若引擎按块替换，这些 AA 字段游戏里等于没写（`hasTargetTrack()` 仍 false → 无锁定按钮）。
- 语义核实（effects-audit 子会话，B_effects.md）：1621 台 tankmodel + 用户存档里 enabled 改装件：637 个 effects Weapon 快照 2176 条匹配顶层；**13 个 unit/mod 的 effects 列表缺顶层武器条目**（如 `us_xm_8/xm_8_protection_improvement` 缺 gunner3 烟雾发射器、`jp_type_3_ka_chi/ka_chi_hull_improvement` 缺 gunner1 机枪，二者在存档均 enabled）；27 个 unit/mod（21 车）effects Weapon 缺顶层叶子（stabilizerDmPart/limitsTable/autoLoader/turret/rotatedTurret…）；effects sensors 常见 = 顶层全部 sensors + 追加 LaserDesignatorSensor。→ **证据倾向逐叶 merge/按 trigger 合并**（不是整表替换）；但旧 KB §三「激光 effects 把 sensors 替换成激光」按此应为误判/旧注入残留。**两种语义下"完整快照=顶层武器"都安全**（merge 时相等不改变、replace 时等价于顶层），而 3 键最小覆写在 replace 语义下会把整把武器清空 → 不能赌。
- 修（`devices.py` 14cdd44）：
  - 删除 `_stab_min_weapon`；`_stab_full_snapshot(w)=deepcopy(w)`；专用 `tank_stabilizer_system_mod/effects/commonWeapons/Weapon` 新建/修复都写**目标顶层整把武器完整快照**（49 键：400 发、pitch(-10,45)、yaw(-110,110)、speed 60/60、turret 9 键、7 个 AA 字段、gunStabilizer…）。
  - `_stab_effects_polluted`：专用快照 flatten != 顶层 Weapon → 判旧/过期；`_heal_polluted_stab` 重建快照=deepcopy(w)；`apply_one` 任意设备 on=True 前先 heal（715d7d6 起；原最小覆写改为整把快照）。
  - `_sync_weapon_keys_to_effects(tree,w,keys)`：`_radar_aa_fields` 往顶层 Weapon 加 7 个 AA 字段后，同步进：专用稳定器快照（整块重建）+ 其它改装件 effects Weapon（按 trigger/blk 匹配，只覆盖本次新增 keys）→ 以后再有顶层 AA/炮塔改动也不会被旧快照盖。
  - 实测（当前装机 Wiesel，in-memory）：heal 后 snapshot==top（49 键、targetMsl 等 7 键全在、bullets=400、limits(-10,45)）、`stab eq=True`、`polluted=False`、`radar eq=True`、roundtrip 0；fresh（radar→stabilizer）快照含 AA 字段、roundtrip 0；虎王/猎豹/铠甲/PRTL 不动。
- 备注：`jammedReloadTime=8.0` 是鼬鼠原生（顶层+武器 blk reloadTime 8.0），不是 effects 改的；effects 改坏的是 `shotFreq`（单发后 8s 弹链重装看起来像"每发装填 8s"）。
- 教训（再次）：KB §五 早写「改 unit 字段前先想 effects；66/129 台坦克 smoke effects 有完整 Weapon 快照」；`_radar_aa_fields` 只写顶层主武器就是踩了这条。任何顶层 Weapon 改动必须同步 effects 副本。

## 补记 fix286（2026-12-15，commit ebf1ba1）：虎王"双稳没了"= smoke effects 快照缺 gunStabilizer
- 现象：用户「虎王双稳没了」。查 F:：虎王 blk 自 12-14 19:23 未变（今天 15:12 安装 aces 只改 Wiesel 一个成员）；top 有 `gunStabilizer`+`stabilizerDmPart=fire_control_system_dm`、DamageParts 有 fire_control/power_system；`tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[gunner0]` **缺 gunStabilizer**（且缺 turret 驱动引用）。15:15 日志：用户在 203–214s 打开/切换 smoke 改装件（`too much modifications in a row` 限频），随后 231.9s 第二次虎王试车 → 启用 smoke 时 effects 的 Weapon 快照按 trigger 覆盖顶层 → 稳定器被盖掉（v3.9.4 `f18fc39`「同步 gunStabilizer 到 effects，否则历史模式不生效」）。全库 577 台带稳定器车统计：**只有虎王** 的 effects Weapon 缺 gunStabilizer。
- 注意：**不能**用"缺 turret/{horDriveDm,verDriveDm}"当判据——326/577 台原生带稳定器车（Type 59、T-62、M1A2T…）turret 也没有这两个字段，照样工作；`463c9fd` v3.8.7 只是给坦歼补引用（对某些车有用），不是通用必需。`stabilizerDmPart` 不在模型命中部件里也有 255/577 原生 → 也不是判据。
- 修：`_stabilizer_issues(tree)`：主炮 `trigger` 对应的 effects Weapon 缺 `gunStabilizer` → 判"已装但不完整"（`equipped('stabilizer')=False`，detail「已装但不完整 → 重新勾选稳定器修复：effects/<mod> 的武器快照缺 gunStabilizer…」）；`_heal_incomplete_stab` 在 `apply_one` 任意设备 on=True 前调用 `_inj_stabilizer` 补齐（同时补 `turret/{verDriveDm,horDriveDm,shootingDmPart}` 并把 `gunStabilizer`+turret 字段同步进 smoke effects 快照）。全库扫描仅虎王命中；原生 M1A2 SEP/T-80U/豹 2A4/猎豹/鼬鼠不误报。
- 实测：当前虎王 `equipped('stabilizer')=False` + 上述 detail；`_heal_incomplete_stab` → 新增 16 叶子（turret 3 键 + smoke effects gunStabilizer 块 9 叶 + effects turret 3 键）；之后 `equipped=True`、detail「垂直/水平，限速 75/75」、roundtrip 0。
- 用户：重启工具 → 虎王稳定器显示"未装/不完整" → 重新勾选稳定器 → 保存并安装 → 双稳恢复（以后开烟雾也不丢）。

## 补记 fix288（2026-12-15，commit 4bcd377）：启用中的改装件 `effects/sensors` **整块覆盖**顶层 `sensors`（鼬鼠雷达全黑真因）+ 全库同类排查

### 结论（纠正/细化前面的 effects 语义）
- **`effects` 对 `sensors` 不是逐叶 merge，而是整块/列表覆盖**：改装件启用时，生效的传感器表 = 该改装件的 `effects/sensors`；原生带激光测距的雷达车都把雷达条目写进 `effects/sensors`（Gepard II=`[sr,fr]`、W2=`[adad search,adad track,LaserDesignator]`、Lvkv=`[triad,utaas,LaserDesignator]`、Maus/虎王含雷达），不是巧合。
- **unit 的 `modifications/<mod>` 只覆盖自己写了的字段，其余吃全局 `char/config/modifications.blk`**：全局 `modern_tank_laser_rangefinder/effects/sensors=[LaserDesignatorSensor]`；unit 只写 `tier` 的车（**鼬鼠 1A4**、3 台 FCS 单元、mod_zbd100）启用该改装件后，顶层 `sensors` 里的雷达被替换成只有 LaserDesignator → **雷达黑**。虎王 unit 块有 `effects`（fix287 fresh 注入时 `_merge_radar_into_effects` 把雷达并进去了）所以没事。
- 八轮复盘（fix245/263/275/277/279/281/283/285/286 全黑）：一直只改 `sensors/DamageParts/sensor/anim/onRadarAs/aac/AA7`，**从没检查/同步过激光测距改装件的 effects/sensors**；fix287 挪 `radio_station_dm` 是必要条件但不充分（虎王能显示证明那条有效；鼬鼠还差 effects 这层）。
- 判据/修复：`_radar_sensor_override_issues(tree)`（Gepard/W2 源雷达车，某改装件的**有效** `effects/sensors` 与顶层雷达无交集 → 判未装、detail 提示重勾）；`_merge_radar_into_effects` 扩展为：unit 无 `effects/sensors` 且全局有 `effects/sensors` → 复制全局 effects 整块进 unit、再把雷达条目并进 sensors（雷达排前，和 W2 原生同构）；`_inj_radar` 已有雷达的修复路径也调用它；`_global_mod_effects(mod)` 读全局定义（缓存）。

### 全库同类排查（2026-12-15，aces 18,601 个单元 blk / 871 台带顶层雷达 / 448 台有改装件 effects.sensors / 447 个 unit-mod 带 effects.sensors；脚本 `fix289/scan*.py`）
1. **雷达会被改装件盖掉（有效 effects.sensors 里一个 type=radar 都没有）**：5 对（修复前 6 对，鼬鼠已修）——
   - `jp_type_81_tansam_fcs` × `modern_tank_laser_rangefinder`（enabled；顶层 `jp_type_81_search`）
   - `uk_sky_sabre_fcs` × `modern_tank_laser_rangefinder`（enabled；顶层 `sw_giraffe_amb`×2）
   - `ussr_buk_m3_fcs` × `modern_tank_laser_rangefinder`（enabled；顶层 `su_9s18m3`×2）
   - `mod_zbd100_zbd100` × `modern_tank_laser_rangefinder` / `laser_rangefinder_lws`（都 disabled；顶层 `sw_triad_search/utaas_track`）
   → 前 3 台是 FCS 单元（防空系统火控/雷达车），和鼬鼠同一陷阱：用户存档启用了激光测距 → 雷达被盖。**修复方案见下（待确认）**。
2. **不是“丢雷达”而是“换雷达/换跟踪器”**（有效 sensors 仍含 type=radar，或换成 Auto tracker）：`mirage_2000_5eg_mk2_greece` MAW 改装件把 `fr_thales_rdy` 换成 `fr_thales_rdy_2`；`tiger_had_france` MAW 换成 `ir_tracker`（radar/Auto tracker）；`germ_boxer_3105`/`il_hunter_afv`/`jp_harimau` 的 `laser_rangefinder_lws` 把 `su_bmp_auto_target_tracker` 换成 `fr_leclerc_auto_target_tracker`。→ 语义是改装件换型（可能有意），工具侧只需别误判。
3. **多个改装件都带 effects.sensors**：5 台——`ah_1w`/`ah_1w_china`/`ah_60_iaf`/`mh_60l_dap`（`MAW_system_heli_false_thermal_targets_large` + `heli_counterMeasures`）与 `mod_zbd100_zbd100`（两套激光测距）。前者每个改装件的 sensors 都含雷达（不丢）；同时启用时谁覆盖谁（多个 effects.sensors 的合并/顺序）未验证，飞机域，暂不处理。
4. **`effects/commonWeapons/Weapon` 与顶层同名枪（同 trigger 且同 blk）不一致**：278 对；**高影响键**（bullets/shotFreq/limits/limitsTable/gunStabilizer/stabilizerDmPart/turret/speed*…）12 对、其中 11 对 enabled。多数是原厂数据或**有意的改装件改写**（`cn_type_86` turret_improvement 改 speedYaw、`us_lav_ad` hydra_70 改 shotFreq、`germ_vsw_flak_41` skirts 改 shotFreq…）→ 不能盲目重建快照。**真正的坑是用户改过的顶层武器字段被启用中的改装件快照盖掉**：
   - **虎王 `tank_smoke_screen_system_mod`**（当前 enabled=False）：effects Weapon 的 `bullets=70`（顶层 7000）、缺 `stabilizerDmPart`、`limitsTable` 旧 → 一旦启用该改装件，用户的 7000 发/稳定器引用/仰角表会被盖（fix286 只补了 gunStabilizer/turret，没同步整把快照）；
   - **鼠式** smoke（enabled）：effects Weapon 缺 `stabilizerDmPart`；`us_m1a2_sep_abrams`/`uk_challenger_2_dorchester` 的改装件也缺 `stabilizerDmPart`（原厂数据；该字段非必需）。
   - AA 跟踪字段 `targetMsl` 被同枪快照盖掉：0 台（fix282 的 `_sync_weapon_keys_to_effects` 后）；`gunStabilizer` 被盖：0 台（fix286 后，仅虎王曾中招）。
   - 建议（待确认）：把「同枪 effects Weapon 快照」纳入工具写入同步（任何改 Weapon 的 kind 都走 `write_with_effects`/`_sync_weapon_keys_to_effects`，别只覆盖部分字段）；对 **用户编辑过顶层武器** 的车，在启用 smoke/保护改装件时提示“会覆盖 n 个字段”，并支持一键把该 effects Weapon 重建为顶层快照（只对同 trigger+同 blk 的条目；不同 blk=有意换炮不动）。
5. **effects 覆盖的其他顶层键（unit-mod 计数）**：`damagePartsOverride` 1262（附加装甲/部件替换，设计如此）、`commonWeapons` 786、`rcostAddParam` 526、`sensors` 447、`aileronBooster`/`elevatorBooster`（飞机）、`nightVision` 383、`rangefinder*` 375、`counterMeasures` 48（**全在飞机/直升机**，坦克 0）、`ActiveProtectionSystem` 9（坦克 0）、`ammoStowages` 5、`tracks` 8、`allowSupportPlane` 115 等。`nightVision`：295 个坦克改装件用 `effects/nightVision`（gunnerThermal/... 热成像替代 IR，符合设计；effects 里保留了 IR 键）。
6. **顺带发现（catalog 缺口）**：`data/radar-sources.json` 漏了 **39 个 `type=radar` 的 sensor blk**（`fr_thales_rdy_2`、`jp_j_apg_1`、`su_9s35/m1`、`su_5n63s`、`us_an_apg_59/66/69`、`uk_marconi_ai_mk24*`、`de_fumo_26/27`、`us_an_mpq_53`、`esm*` 等）→ `_is_radar_blk` 误判（如 mirage 的 RDY-2 不被当雷达）、雷达源下拉缺项；建议按 KB §60 判据（type==radar）重建 catalog，或 `_is_radar_blk` 查不到时回退读 sensor blk 的 type。

## 补记 fix290（2026-12-15）：用户确认「修 A+B+C」——泛化雷达 effects 合并、同枪 effects Weapon 快照写顶层、radar catalog 重建

- **A 雷达**：`_radar_sensor_override_issues` 泛化到所有带顶层雷达的车（判据：有效 `effects/sensors` 里一个 type=radar 都没有才算丢；换雷达/换跟踪器不算）；`_inj_radar` 修复路径在 override 时合并（用当前树雷达条目）；「模型无雷达节点却有 anim 字段」只对 Gepard/W2 注入源判（M163/Chaparral/Machbet 原生跟踪器不再误标）；`_search_radar_entries` 增加 `transivers/common`（FCS 雷达 / ZSU-23-4/37-2，23 台显示恢复；97 台纯 auto-tracker 仍排除）。已修：Type 81 / Sky Sabre / Buk-M3 FCS + mod_zbd100（effects 复制全局 + 并雷达；eq True、roundtrip 0）。
- **B 同枪 effects Weapon 快照**：`devices.sync_samegun_effects_weapon(tree, unit, arch)`；触发点=`save.apply`（用户编辑的车，返回 `effSync`）与 `install()`（兜底历史编辑过的车，按每车原版快照 `original-baseline` 判定「本车武器被改过」）。规则：本车顶层武器相对原版快照有改动 → 该车所有同 trigger+同 blk 的 effects Weapon 重建为顶层当前快照；不同 blk/trigger 不动；顶层==原版的（原厂不一致）不动。已写：虎王 smoke（gunner0 bullets 7000/stabilizerDmPart/limitsTable + gunner1 + gunner3 barrelDP）、鼠式 smoke（stabilizerDmPart）、ussr_bmpt smoke（pitch/limitsTable/verNode…）；Gepard 1a2（顶层==原版，仅原厂快照差异）不动。
- **C catalog**：`tools/extract_radar_sources.py` 增加改装件 `effects/sensors` 扫描 + 未引用 type=radar 兜底；`data/radar-sources.json` 重建为 615 sensors；39 个漏掉的 type=radar 全部补齐（`fr_thales_rdy_2`、`jp_j_apg_1`、`su_9s35`、`su_5n63s`、`us_an_apg_59/66/69`、`de_fumo_26/27`、`us_an_mpq_53`、`uk_marconi_ai_mk24*`、ESM* 等）。
- 装机：只改 7 个 blk 成员（3 FCS + mod_zbd100 + 虎王 + 鼠式 + bmpt）；原生车逐字节不变；roundtrip 0。

## 补记 fix297（2026-12-15）：effects 还会覆写 `ammoStowages/.../<格>/count`

- 全库扫描（aces 18k blk）：5 台车的改装件 effects 里有 `ammoStowages` 路径（不只 `commonWeapons`）：
  `us_lav_ad`/`lav_ad_hydra_70`（ammo1 格 770/385、ammo2/ammo3 多格 count=1 + 追加格）、
  `uk_tog_2`/`tog_project_upgrade`（ammo1/ammo2 部分格 count=1）、
  `ussr_bmp_1`+`germ_bmp_1_ddr`/`bmp_1p_turret_improvement`（ammo1/ammo2 格 count=1）、
  `cn_type_86`/`type_86_turret_improvement`（同上）。
- 所以只改顶层 `ammoStowages/.../count`，**启用改装件时会被 effects 旧值盖回**（同 §56 的"改表层"）。
- fix297 处理：`belts.py::_sync_stowage_effects` 按「同 block 序号 + 同名格」把 effects 里覆写了 count
  的格同步成新值（多块结构 effects 里也是多块，如 BMP-1 ammo2 两块、LAV-AD ammo2 两块）；其它
  effects 字段（weaponTrigger/removeLoadedAmmo/fatalFire…）不动。
- ISU-152 的 `152mm_ussr_APHEBC_ammo_pack`/`HEAT_ammo_pack` 在 aces 里是**空节点**（只有解锁/经济
  口径在 wpcost：`maxCount=60` 等）→ 不构成 effects 覆写；别看到 `_ammo_pack` 名字就往 effects 里找。
- 校验：`fix297/t_stow.py`（LAV-AD 1155→2000 顶层 1000/1000 & effects 1000/1000；TOG-2 68→100 effects 格全对齐）。
