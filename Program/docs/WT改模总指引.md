# WT 改模总指引（一份就够）

> 战争雷霆离线版（F:\WarThunderOffline）改模型/改载具的完整操作手册。
> 全部内容来自本工具的实际解包与验证，可照着做。
> 贴图/材质这块先跳过（不折腾），本指引只覆盖「建模 → 进游戏」这条主线。

---

## 一、快速开始

### 1.1 环境

| 项 | 路径 |
|---|---|
| 游戏 | `F:\WarThunderOffline`（只改这个离线版，别动官方安装） |
| 工具 | 双击 `网页版.bat` → 浏览器开 `http://127.0.0.1:8850` |
| Blender | 桌面快捷方式（Steam 版） |
| Python | `F:\WarThunderOffline\runtime\python\python.exe`（工具脚本都用它跑） |
| 备份 | 工具右上角「备份/回滚」，装机前自动备份到 `work\_before-*` |

### 1.2 三条主线

| 想做什么 | 走哪节 |
|---|---|
| 改现有载具的数值（发动机/装甲/挂载/弹药） | 第二节（用工具界面） |
| 换模型（把某架飞机/坦克换成你自己的网格） | 第三～五节（Blender + 脚本） |
| 造一个全新的载具 id | 第六节 |

---

## 二、改数值（工具界面，最常用）

打开工具网页后：

| 页面 | 能改什么 |
|---|---|
| 载具 | 列表/搜索；点开进入各功能页 |
| 气动 | 空重、起飞重量、油量、发动机功率曲线、散热、过载 |
| 弹药 | 机炮/弹链/单发参数、携弹量、代发容量（`bulletsCartridge`） |
| 挂载 | 新增/替换/删除挂载、挂架、自定义预设、武器自定义 |
| 电子 | 火控（CCIP/CCRP/EEGS）、RWR、雷达 |
| 装甲 | 结构 HP、装甲质量、部件 |

**改完必须**：`应用改动` → `保存并安装`（退出游戏再点）→ 看完整性校验「异常 0」。

### 关键字段位置（背下来省事）

| 想改 | 位置 |
|---|---|
| 携弹量 | 载具 blk `commonWeapons/Weapon/bullets` |
| 代发/弹夹 | 武器 blk `bulletsCartridge`（飞机机炮有效，坦克没有） |
| 发动机功率 | `EngineN/Compressor` 的 `Power0/PowerConstRPM0/PowerAtCeiling0` |
| 空重/起飞/油量 | `Mass/EmptyMass`、`Takeoff`、`MaxFuelMass0` |
| 武器威力 | `bomb`/`rocket` 块的 `explosiveMass`、`explosiveType`、`hitPower`、`nearHitPower` |
| 挂载显示 | char `wpcost` 的 `weapons/<目录_文件名>` 条目 + `weaponmask` |
| 研发门槛 | 挂载条目 `reqModification`（删掉=无条件可用） |

---

## 三、换模型：Blender 端

### 3.1 装插件（一次）

1. Blender → 编辑 → 偏好设置 → 插件 → 安装…
2. 选 `E:\DSH\_wt\WTModTool\blender_wt_export.py`
3. 勾选「WT 模型导出」

### 3.2 导出网格

1. 选中你的网格（可多选）
2. 3D 视图按 `N` → 侧栏「WT」标签
3. 点「导出 WT 模型」→ 存成 `我的模型.json`

导出内容：顶点 / 法线 / UV / 三角形索引，坐标自动转成游戏模型空间
（`y, -x, z`：机头 +Y → 游戏前 +X，上 +Z → 上 +Z，右 +X → 左 -Y；实测 A5M4 原始模型得出）。

### 3.3 建模要注意

| 项 | 建议 |
|---|---|
| 朝向 | 机头朝 **+Y**（导出的前方向） |
| 单位 | 按米建，别缩放 |
| 原点 | 放在模型中心附近 |
| 面数 | 先几千面验证，再细化 |
| 法线 | 朝外（否则会黑/不可见） |
| 挂点 | 有挂点需求时，节点名要和武器预设的 `emitter` 一致 |

---

## 四、写进 .grp

### 4.1 命令

```powershell
cd E:\DSH\_wt\WTModTool
F:\WarThunderOffline\runtime\python\python.exe wtmesh.py "原模型.grp" "我的模型.json" "我的模型.grp"
```

实例：

```powershell
F:\WarThunderOffline\runtime\python\python.exe wtmesh.py `
  "F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp" `
  "D:\我的模型.json" "D:\a5m_new.grp"
```

### 4.2 它会做什么

1. 读原 `.grp` 的全部资源；
2. 把所有模型资源（`classId 0xB4B7D9C4`）的网格换成你的；
3. **每个 LOD 各挑一个 elem 画新网格**（其余 elem 三角形数清零 → 旧模型完全不显示，
   远近都看得到）；优先挂到 `fuse` 等「矩阵中性」的节点，避开 flare1 这类带旋转/
   位移的节点（否则整机替换后模型会被那个矩阵搬走、绕 X 转 45°）；
4. 顶点按 16 位归一化短整型存，工具会按新网格包围盒自动重算量化用 offset/scale，
   越界的网格不会再被「压扁」；
5. 重新打包 `.grp`。

输出提示 `已写模型资源: ['a5m4@fuse', 'a5m4_cockpit@fuse']` 就成功了（`@fuse` 是新网格挂点）。

### 4.3 装进游戏

1. 备份原文件：
```powershell
Copy-Item "F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp" "F:\WarThunderOffline\work\a5m.grp.bak"
```
2. 覆盖：
```powershell
Copy-Item "D:\a5m_new.grp" "F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp" -Force
```
3. 进游戏 → 机库看模型。

---

## 五、模型工具（命令行速查）

### 5.1 看模型里有什么资源/节点

```powershell
F:\WarThunderOffline\runtime\python\python.exe dynmodelwrite.py "路径\xxx.grp"
```
输出节点名（挂点/螺旋桨/起落架都在这里）。

### 5.2 改节点名

```powershell
F:\WarThunderOffline\runtime\python\python.exe -c "
import sys; sys.path.insert(0,r'E:\DSH\_wt\WTModTool')
import grp as G, dynmodelwrite as DW, grpwrite as GW
src=r'原模型.grp'; info=GW.read_entries(src)
for e in info['entries']:
    if e['classId']==0xB4B7D9C4:
        e['data']=DW.rename_nodes(e['data'], {'bomb1':'de_sc250'})
GW.write_grp(r'改后.grp', info['entries'], info['resData'], info['resDataNum'])
"
```

### 5.3 只换某个缓冲的顶点（保持原拓扑）

```python
import dynmodelwrite as DW
res = open('模型资源.bin','rb').read()
new = DW.shift_buffer_positions(res, 0, (0, 1, 0))   # 整体上移 1 米
```

### 5.4 整机替换

```python
DW.replace_model_all(res, positions, normals, uvs, indices, 0)
```

---

## 六、造全新载具（新 id）

### 6.1 复制现有载具文件

以 `a5m4` 为母本，复制并改名成 `my_fighter`：

```
aces: gamedata/flightmodels/my_fighter.blk
aces: gamedata/flightmodels/fm/my_fighter.blk
aces: gamedata/flightmodels/performance/my_fighter.blk
aces: gamedata/flightmodels/weaponpresets/my_fighter_default.blk
char: config/wpcost.blk 里复制 <a5m4> 条目 → 改名 my_fighter
char: config/shop.blk   把 my_fighter 加进对应国家/等级的 range
char: config/unittags.blk  复制 <a5m4> 条目 → 改名 my_fighter（visibleBaseTag 决定科技树是否可见，漏了就不显示）
lang: lang/units.csv    加一行 my_fighter;"我的战斗机"
```

### 6.2 改哪些字段

1. `my_fighter.blk` 的 `model` → 你的模型名（对应 `.grp` 文件名）；
2. `fm/my_fighter.blk` 的质量/发动机（照抄母本先能飞）；
3. `wpcost` 的 `hasWeaponSlots`：**有=true 走新格式，没有=旧格式**；
4. `weapon_presets`/`WeaponSlots` 里的武器 `blk` 指向你要挂的武器。

### 6.3 注意

- 新文件路径**必须全小写**（有大写引擎读不到，出击直接报 BLK not found）；
- `shop.blk` 不加就不出现在科技树；
- `lang/units.csv` 不加就显示成原始 id。

---

## 七、模型格式（懂了才能自己改）

### 7.1 文件在哪

| 类型 | 路径 |
|---|---|
| 飞机模型 | `client/content/base/res/aircrafts/<模型名>.grp` |
| 坦克模型 | `client/content/base/res/tanks/` |
| 舰船 | `client/content/base/res/ships/` |
| 装备/挂架 | `client/content/base/res/equipment/` |
| 座舱 | `client/content.hq/pkg_cockpits/res/` |
| 贴图 | 同目录 `*.dxp.bin`（本指引不涉及） |

载具 blk 的 `model` 字段 → 去对应目录找 `<模型名>.grp`。注意模型可能是**家族包**（`germ_fw_190.grp` 里装多架变体）。

### 7.2 GRP2 结构（已完全逆出）

```
0x00 "GRP2"  0x04 dataStart-8  0x08 dataStart-4  0x0C fileSize-0x10
0x10 nameMapOff/Num  0x20 entriesOff/Num  0x30 resDataOff/Num
entries : num × 0xC = { u32 classId, u32 dataOffset, u16 realResId, u16 resv }
资源体 = 下一块 offset 差；压缩资源 classId 0xACE50000 = [u32][u32 len|0x40000000][zstd]
```

### 7.3 模型内部（dynModel）

```
[0x14 头][顶点块][lodsDump][名字块][各 LOD 的 scene…][尾部 4 字节]
顶点块 = [u32 块长][zstd 帧] → 表头 + 缓冲表 + 通道声明 + 顶点 + 索引
```

**elem（48 字节，决定画什么）**：

```
+8  material(u64)     材质
+16 vdata(u64)        用第几个顶点缓冲
+36 firstIndex(u32)   索引流起点
+40 triangles(u32)    画多少个三角形
```

**关键坑：scene 没有长度前缀**，每个 scene 的大小来自 lodsDump 的 LOD 表。

---

## 八、排错表

| 现象 | 原因 | 处理 |
|---|---|---|
| 科技树没有新载具 | 没加进 `shop.blk` | 加进 range 列表 |
| 机库模型空白/报错 | `model` 指向的 .grp 不存在 | 改成现有模型名或放好文件 |
| 模型能看见但方向不对 | 坐标转换不匹配 | 改插件里 `CONVERT` 矩阵 |
| 模型是黑的 | 法线朝里 | Blender 里反转法线 |
| 挂载列表没有武器 | wpcost 没条目 / 路径大写 | 检查派生键 + 全小写 |
| 挂载条目不显示 | `reqModification` 指向未研发改装件 | 删掉该字段 |
| 进游戏崩溃 | 有成员路径带大写 | 全部小写重打 |
| 改了没生效 | 没点保存并安装 / 游戏没退 | 按第二节流程 |
| 模型只有远处能看见 | 新网格只挂 LOD0（老版本） | 新版每个 LOD 都画；仍有问题就调原点与尺寸 |
| 模型整体歪斜/平移 | 挂到带旋转/位移的节点（如 flare1） | 新版自动挑 fuse 等中性节点；或 `--node` 指定 |
| 模型被压扁/顶点卡住 | 顶点超出原模型包围盒（16 位归一化越界） | 新版自动重算 offset/scale，老脚本请升级 |

---

## 九、验证命令

```powershell
# 1) 看 .grp 里有哪些资源、模型有多少节点
cd E:\DSH\_wt\WTModTool
F:\WarThunderOffline\runtime\python\python.exe dynmodelwrite.py "F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp"

# 2) 确认游戏里能读到你的新文件（必须精确小写匹配）
F:\WarThunderOffline\runtime\python\python.exe -c "
import sys; sys.path.insert(0,r'E:\DSH\_wt\WTModTool')
import wtlib as W
a=W.Package('aces', r'F:\WarThunderOffline\client\aces.vromfs.bin'); a.open()
ps=a.paths()
print('新文件在:', 'gamedata/flightmodels/my_fighter.blk' in ps)
print('含大写的成员:', [p for p in ps if p!=p.lower()][:5])
"
```

---

## 十、实测状态（本机已验证）

| 能力 | 结果 |
|---|---|
| .grp 解包 → 重打包 | PASS（资源逐字节一致） |
| 模型节点改名 | PASS |
| 整机替换（新网格顶掉旧模型） | PASS（每个 LOD 留 1 个 elem，147 个 elem 其余清零） |
| Blender 插件在真机导出 | PASS（Blender 5.3 无头实测：轴向/法线/UV/去重逐项校验） |
| Blender JSON → wtmesh.py → .grp → 重新解析 | PASS（几何落点、挂点、每 LOD 绘制数逐项校验） |

**还没验证的**：进游戏看实际显示效果（需要你启动离线版，按 4.3 备份并覆盖后进机库确认）。

---

## 十一、已知限制

- 新网格**沿用原模型材质/贴图**（取挂点节点的材质，不折腾贴图的话这样够用）；
- 不生成骨骼蒙皮，也**不做多 LOD 减面**（每个 LOD 都画同一份全精度网格，远处略耗但不会消失）；
- 模型家族包里的多个变体会一起被替换（`wtmesh.py` 会替换所有模型资源）；
- 顶点位置按 16 位归一化存储，量化 offset/scale 会自动按包围盒重算，精度约「包围盒尺寸 / 32767」，超大模型会有轻微台阶。

---

## 十二、文件清单

| 文件 | 用途 |
|---|---|
| `WT改模总指引.md` | 本文件，全部操作 |
| `blender_wt_export.py` | Blender 插件（导出 JSON） |
| `wtmesh.py` | 网格 JSON → .grp |
| `dynmodelwrite.py` | 模型内部工具（改名/换顶点/整机替换） |
| `grpwrite.py` | .grp 打包工具 |
| `网页版.bat` | 启动工具界面 |
| `全拆包解析.md` / `新载具开发手册.md` / `知识库.md` | 更细的数据资料（需要时查） |

---

## 十三、跨国复制（改国籍，做跨国编队）

在工具顶栏点 **⇄ 跨国复制**（先打开一个载具）。

### 13.1 它能做什么

把当前载具**复制一份到指定国家的科技树**，用来组「跨国编队」：

1. aces：复制机体 blk + `fm/` + `performance/` 成新 id；
2. char wpcost：复制条目并把 `country` 改成目标国家；
3. char shop.blk：在目标国家对应分支的 `range` 里加一条（带等级）；
4. 记录到 `_cross_nation.json`，随时可移除。

### 13.2 用法

| 项 | 说明 |
|---|---|
| 目标国家 | 下拉选（10 个国家） |
| 科技树分支 | 空战 / 直升机 / 陆战 / 远洋海军 / 绿水海军 |
| 新 id | 留空 = `原名_国家`（如 `a5m4_usa`） |
| 等级 rank | 留空 = 沿用原等级 |

点「复制一份」→ 顶部「已改 N 项」+1 → 点 **保存并安装到游戏** 才落盘。

### 13.3 移除

同一个对话框下方列出**已有的跨国副本**，每条后面有「移除」——删掉 shop 条目、wpcost 条目、复制出来的机体文件，一步干净。

### 13.4 实测

```
复制: a5m4 → a5m4_usa（country_usa / aviation / rank 5）
列表: [('a5m4_usa','country_usa',5)]
移除: 成功，列表清空；shop/wpcost/aces 三处都清干净
```

### 13.5 注意

- 复制体**沿用原模型**（同一架飞机的模型/贴图），只是换国家上树；
- **名字暂时显示成新 id**（如 `a5m4_usa`），因为没有写语言表——要中文名需要另行处理；
- 装机后进游戏，在目标国家的科技树里找新 id；编队里就能和该国载具同队。
### 13.6 科技树增删（把已有载具放进/移出某国树）

```powershell
# 加进日本空战 1 级（不复制文件，只上树）
POST /api/save {"changes":[{"kind":"tech_tree_add","unit":"my_fighter","country":"japan","branch":"aviation","rank":1}]}
# 从所有国家树里移除
POST /api/save {"changes":[{"kind":"tech_tree_remove","unit":"my_fighter"}]}
```

### 13.7 载具价格（买不了就查这里）

```powershell
POST /api/save {"changes":[{"kind":"vehicle_economy","unit":"my_fighter",
  "value":700,"reqExp":2900,"trainCost":200,"delFields":["costGold"]}]}
```

- `value` = 银狮价，**0 会导致买不了**；
- `costGold` 存在 = 金币机（和 `value` 混用会出问题）；
- 复制出来的载具 `value` 默认是 0，必须设一个正常价（同级参考：f1m2=700 / a5m4=2100）。
### 13.8 网页科技树某个载具重复/错乱怎么办

手工把一个载具加进 `range` 时，如果它没有 `reqAir`（研发前置），布局算法会把它排进两条线，
网页科技树就会「同一个载具出现两次、行数变多」看起来像坏了。

已修：服务端出布局时按 id 去重，只保留第一个。`r`n`r`n**高级载具栏（重点）**：想让复制体直接进「高级载具栏」而不是主线，目前没打通——强制建独立高级块会写不进去/导致布局错乱，已回滚。要在主线之外的独立栏显示，需要游戏认可的高级载具标记（不在 shop.blk 里），还在查。
如果还是错乱，把该载具从树上移除再重加：

```powershell
POST /api/save {"changes":[{"kind":"tech_tree_remove","unit":"my_fighter"}]}
```