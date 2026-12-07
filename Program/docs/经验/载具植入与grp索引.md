# 载具植入与 grp 模型索引（第一手经验）

> 来源：2026-12-04 ~ 12-06，把 2.62 测试服的 J-35 往 2.61.0.11 离线版植入的实战。
> 所有数字都是在本机实测得到的；标注「未验证」的地方是真的没拿到证据，别当结论用。
> 路径约定：`G = F:\WarThunderOffline`（离线版），`DEV = E:\WarThunderDev`（测试服 2.62.0.21）。

---

## 0. 一句话结论

**载具 = 4 本账本 + 1 个模型索引。** 载具本体（blk）能加载、商店能看到、资料卡能开，
和「3D 模型能不能显示」是**两件互不相干的事**：
前者靠 aces/char/lang，后者靠 `content/base/res/grp_hdr.vromfs.bin` 里的 **resource-pack 索引**。
这次踩的所有坑，基本都是「以为这四件事是一件」。

---

## 1. 四本账本模型

| 层 | 归档 / 文件 | 里面是什么 | 谁在读 | 缺了的表现 |
|---|---|---|---|---|
| **A aces** | `G\client\aces.vromfs.bin` | 单位 blk、挂载预设、`fm/*.blk`、`dm/*`、武器、传感器 | **引擎（C++）** | `File not found: 'gamedata/flightModels/<id>.blk'` → **FATAL，启动/机库预取就崩** |
| **B char** | `G\client\char.vromfs.bin` | `config/wpcost.blk`、`config/shop.blk`、`config/unittags.blk`、`config/modifications.blk` | 客户端 GUI | 商店不出现 / 不能挂载 / 科技树不显示（**UI 级，不崩**） |
| **C lang** | `G\client\lang.vromfs.bin` | `lang/units.csv`（key 是 `"<unit>"` 与 `"<unit>_shop"`）、`units_weaponry.csv`、`units_modifications.csv` | 客户端 GUI | 界面显示内部 id（**观感级**） |
| **D 发现层** | `G\Mod\<modid>\{mod.json,vehicles.json,native\*.blk}` + `G\Mod\config.json` | 谁把上面三本账本连起来 | `backend/mod_loader.py` + 客户端 `modregistry.nut` | 游戏根本不知道有这台车 |

**关键分界**：A 层缺失 = 引擎级致命；B/C 层缺失 = UI 级可恢复。判断故障时先问「崩在引擎还是坏在界面」。

### 1.1 单位 blk 的三套命名空间（最容易错的一条）

| 类型 | 正确路径 | 2.61 实测成员数 |
|---|---|---|
| 陆战 | `gamedata/units/tankmodels/<unit>.blk` | 1,617 |
| 海战 | `gamedata/units/ships/<unit>.blk` | 2,412 |
| 空战/直升机 | `gamedata/flightmodels/<unit>.blk` | 1,665 |

**`gamedata/units/flightmodels/` 在归档里一个成员都没有（实测 0）。**
`backend\mod_loader.py:414-415` 现在是对的（`air_unit` 分支），但 12-04 那会儿它把
aircraft 写进 `gamedata/units/flightmodels/`，导致一次性加的 204 台里 84 架飞机全废。
`mod_loader.py:412-413` 的注释记录了另一个 agent 实测到的崩溃点：
`flightModel.cpp:6197 FATAL「FM blk ... not found」`。

### 1.2 走 Mod 路由时 char 层为什么常常「不用改」

客户端 `gui/scripts/offline/modregistry.nut` 在内存里做 overlay：
`get_wpcost_blk` / `get_unittags_blk` 用 `target.setFrom(blk[entry.modBase])` 从**宿主**复制，
`get_shop_blk` 把条目塞进 `<country>/<shopGroup>` 的 range 里。
所以只要 `base` 是 2.61 里存在的车，**char 一个字节都不用动**（代价：挂载/名字继承宿主）。

飞机另有一条「别名路线」（`server.py::_cross_mod_ensure_alias`，`server.py:3038`）：
把 `<母体>_modbase` 写进 `G\data\unit-catalog.json`（`inShop=False`、`modAliasFor` 标记），
让 `entry.modBase` 指向一个**char 里没有 wpcost 的别名** → 客户端 overlay 因
`sourceBlock == null` 直接 `continue`，于是游戏用我们自己写进 char 的母体克隆。
这是「既要 Mod 路由、又要自定义挂载」的正解。

---

## 2. grp_hdr 模型索引机制（本次最硬的成果）

### 2.1 事实：引擎不直接打开 `.grp`

`G\client\content\base\res\grp_hdr.vromfs.bin`（2.61 3,102,396 B / 3,300 成员）
是**模型包索引**，里面有：

```
respacks.blk
  gameResPacks {  pack:t = "aircrafts/air.grp"  ... }     ← 2443 条（2.61）
  ddsxTexPacks {  pack:t = "aircrafts/xxx.dxp.bin" ... }  ←  856 条（2.61）
  hash_md5     {  "aircrafts/air.grp":t = "<md5>" ... }    ← 3299 条 = 2443 + 856
aircrafts/<pack>.grpcache.bin     ← 每个包一份「预解析头缓存」，与包数严格一一对应
aircrafts/<pack>-hq.dxp.bincache.bin
```

实测对照（2.61 vs 2.62）：`respacks.blk` 顶层三节**完全相同**；
`gameResPacks` 2443 → 2476；`ddsxTexPacks` 856 → 882；`hash_md5` 3299 → 3358
（**= 两节之和**，说明 `hash_md5` 是两张表合并的哈希表）。

**登记条目就是一个纯字符串** `"pack":t = "aircrafts/air.grp"`，**没有** `class` / `respackId` /
`priority` 之类字段（已逐字段 dump 确认）。

**`hash_md5[name]` 的值 = 该 `.grp` 文件的真实 md5**（两边实测吻合：
`aircrafts/air.grp` 2.61 `aa02e0fe189a23540dc9ba42c5395f26`、2.62 `e3ed6a3fee8ae08177e75315c3365c3f`）。

**推论（有日志实证）**：只把 `j_35.grp` 放进 `content/base/res/aircrafts/` 而不登记，
引擎报：

```
100.27 APP  $11 load_resource_failed resource j_35 not loaded
100.27 [E]  Creation of entity 77825<aircraft> is not possible, as some (1) resources are missing
```

—— 包在盘上、格式自校验通过，**只因为不在索引里就加载不到**。这就是「必须登记」的实证。

### 2.2 `.grpcache.bin` 规则（已双版本精确验证）

**规则**：

```
cache_len = dataStart + max(off2_rel) + 8
cache     = grp_bytes[:cache_len]          ← 就是该 .grp 的「前缀」，不是别的编码
其中 dataStart = u32@0x04 + 8
     off2_rel  = 每行 resData.off2 里 >= dataStart 的那些减去 dataStart 的最大值
```

实测：

| 包 | dataStart | max(off2_rel) | 实测 cache | 预测 | 内容 = grp 前缀 |
|---|---|---|---|---|---|
| 2.61 `aircrafts/air.grp` | 60,352 | 940 | 61,300 | **61,300** | ✅ |
| 2.62 `aircrafts/air.grp` | 62,440 | — | 63,418 | **63,418** | ✅ |
| 2.61 `aircrafts/bf_109b_2.grp` | 416 | 12 | 436 | **436** | ✅ |

随机抽样 **58 个原生包**，**57 个**精确吻合。

### 2.3 GRP2 格式铁律（写了 3 次才对）

```
0x00 "GRP2"
0x04 dataStartOfs-8 ; 0x08 dataStartOfs-4 ; 0x0C fileSize-0x10
0x10 nameMapOff/Num ; 0x20 entriesOff/Num ; 0x30 resDataOff/Num
0x40 起：名字区（NUL 分隔的字符串），nameMap = Num×u32 指向名字的绝对偏移
entries : Num × 0xC = { u32 classId, u32 dataOffset, u16 realResId, u16 resv }
resData : Num × 0x18 = { u32 classId, u16 resId, u16 realResId, u32 off2, u32 parentCnt, u64 pOff }
数据区  ：dataStart 起 = [依赖表] + [各资源原始字节]
```

从 2.62 的 `air.grp` 里 j_35 的真实条目反推出来的**铁律**：

1. **`entries[i].realResId` 必须等于入口索引 i（稠密 0..N-1）**。
   —— 我第一版把 air.grp 里的原始索引（183..187）原样搬进新包，错。
2. **`resData[].off2` 是「绝对文件偏移」**，指向数据区开头的依赖表；不依赖时写 **0**。
   —— 我第一版写了「相对值」（0x6A < dataStart，非法），错。
3. **`resData[].resId` == 入口索引**（稠密）。
4. **`resData` 不按 class 排序！** 实测 2.62 air.grp 前 12 行是
   `0xB4,0xB4,0x56,0xB4,0x56,0xB4,0x56,0xB4,0x56,0x56,0xB4,0x56` 交错排列。
   —— 我曾按「模型→动画→骨架→动画树→角色」排序，是**错误假设**（不影响 resId 查找，但不是原生形态）。
5. 资源级压缩：`classId == 0xACE50000` 的行，数据是 `{u32, u32(size|0x40000000)} + zstd 帧`；
   `j_35_collision` 就是这种。
6. `classId` 速查：`0xB4B7D9C4` DynModel、`0x56F81B6D` Skeleton、`0x8F2A701A` AnimTree、
   `0x40C586F9` Anim、`0xA6F87A9B` Character、`0xACE50000` CompressedData。

j_35 在 2.62 `air.grp` 里的真实形态（可照抄）：

```
E[183] j_35_char      class=0xA6F87A9B off=0x0256F240 realResId=0x00B7 (=183 ✓ 稠密)
E[184] j_35_animtree  class=0x8F2A701A off=0x0256F260 realResId=0x00B8
E[185] j_35_skeleton  class=0x56F81B6D off=0x0257EC70 realResId=0x00B9
E[186] j_35           class=0xB4B7D9C4 off=0x0258F620 realResId=0x00BA
E[187] j_35_anim      class=0x40C586F9 off=0x031BCA60 realResId=0x00BB

R[362] class=0xB4B7D9C4 resId=0x00BA off2=0            pc=0   ← 模型：off2 必须 0
R[363] class=0x40C586F9 resId=0x00BB off2=0            pc=0   ← 动画
R[364] class=0x56F81B6D resId=0x00B9 off2=0            pc=0   ← 骨架
R[925] class=0x8F2A701A resId=0x00B8 off2=0x0000F452   pc=1   ← 动画树：绝对偏移
R[1022]class=0xA6F87A9B resId=0x00B7 off2=0x0000F63A   pc=4   ← 角色
（dataStart=62,440：0xF452-0xF63A 分别相对 0x6A / 0x252）
```

`j_35_collision` 不在 air.grp，而在 `aircrafts/aircraft_logic.grp`（class `0xACE50000`，35,024 B）。

### 2.4 已知例外：`avn_britain_shore` 差 32 字节

`aircrafts/avn_britain_shore.grpcache.bin` 实测 872 B，按规则预测 840 B（**+32**）。
很可能该包出厂后被更新过、缓存没同步。**这类个别差异不影响规则本身**，
但做逆向/重建时若碰到「缓存对不上」，先排除这种「缓存过期」而不是怀疑规则。

### 2.5 读取探测 recipe（只读、安全）

```python
import sys; sys.path.insert(0, r"E:\DSH\_wt\WTModTool")
import wtlib as W
h = W.Package("grp", r"F:\WarThunderOffline\client\content\base\res\grp_hdr.vromfs.bin"); h.open()
t = W.dec(h.member_bytes(h.resolve("respacks.blk")), h.arch)      # blk 树
packs = [str(getattr(p, "value", p)) for p in W.all_of(W.first(t, "gameResPacks"), "pack")]
md5   = W.gvt(W.first(t, "hash_md5"), "aircrafts/air.grp")
cache = h.member_bytes(h.resolve("aircrafts/air.grpcache.bin"))
```

`wtlib.dec()` 在 `E:\DSH\_wt\WTModTool\wtlib.py:299`；`respacks.blk` 是 `0x01` 开头（FAT，无字典），
用任意 `arch` 都能解。

---

## 3. 追加进 `air.grp` 的离线重建法（已验证 PASS）

产物在 `E:\DSH\_wt\WTModTool\work\_j35-airgrp-test\`（**不写游戏目录**）：

| 文件 | 大小 |
|---|---|
| `air.grp` | **268,019,416 B (255.60 MB)**（原 254,957,757 B） |
| `air.grpcache.bin` | **61,656 B** |
| `report.json` | 校验报告 |

### 3.1 为什么选「追加进 air.grp」而不是新独立包

- 测试服里 j_35 本身就在 `air.grp` 里（不是独立包），有「正确答案」可对照；
- `air.grp` 本来就在 `gameResPacks` 白名单里 → **不需要新增条目**，只改 `hash_md5` + 覆盖缓存；
- 新独立包要新增登记，而「引擎是否接受新增包」这一点**至今未验证**。

### 3.2 布局与平移（实测数字）

```
旧: 254,957,757 B  dataStart=60,352  entries=1,035  resData=1,035  nameMap=1,035
    首个资源 off=0xEF80   依赖表区 = 0xEF80-0xEBC0 = 960 B   max(off2_rel)=940
新: 268,019,416 B  dataStart=0xED08  entries=1,041  resData=1,041  nameMap=1,041
    头部增长 = 328 B（名字区 + nameMap + entries + resData）
    依赖表追加 = 12 B（j_35_char 的 4 个 u16 + j_35_animtree 的 1 个 u16，含 0xFFFF 结尾）
    总平移量 shift = 340 B
    → 全部 1,035 个 entry.offset 与所有绝对 off2 统一 +340
    → 6 个新资源追加在旧数据区末尾（8 字节对齐）
新版式：header | 旧依赖表 | 新依赖表 | 旧数据区 | 新资源
```

**新依赖表里放什么**（按名字映射，不要照抄旧索引）：
`j_35_char → [j_35, j_35_skeleton, j_35_animtree, FFFF]`（parentCnt=4）、
`j_35_animtree → [j_35_anim]`（parentCnt=1）。
对应 `off2` = `newDataStart + 新依赖表在表区内的相对偏移`。

### 3.3 校验方法（逐个资源 md5，务必照做）

```python
# 旧资源：位置变了、内容必须不变
for i in range(1035):
    old = read(OFF_AIR, old_off_i, size_i); new = read(NEW, new_off_i, size_i)
    assert md5(old) == md5(new)
# 新资源：要与 2.62 源包逐字节一致
for n in NEW_NAMES: assert md5(new_pack.raw(n)) == md5(dev_pack.raw(n))
```

本次结果：**1035/1035 原有资源内容逐字节一致（0 处不匹配）**；**6/6 新资源 md5 全中**。
格式自检：`realResId` 稠密 0..1040 ✅、`resData.resId` 稠密 ✅、
绝对 `off2` 全落在 `[dataStart, 首个资源)` ✅、所有 `entry.offset` 在文件内 ✅、
旧名字表同索引逐字一致 ✅。

### 3.4 落地时要一起改的三样

```
1) G\client\content\base\res\aircrafts\air.grp                ← 换成本次产物（255.60 MB）
2) G\client\content\base\res\grp_hdr.vromfs.bin
     - respacks.blk : hash_md5["aircrafts/air.grp"] = <新文件真实 md5>
                      本次 = 268942550e711d2493eca17f097aa73b
     - 成员 aircrafts/air.grpcache.bin = 新 air.grp 的前 61,656 字节
3) 备份：旧 air.grp 243.15 MB + 旧 grp_hdr 3.10 MB（回滚成本高，务必先备份）
```

### 3.5 遗留风险（未验证）

- 引擎是否接受「被改过的 air.grp」（`hash_md5` 与缓存都同步后）——**没有跑过**；
- 若 `hash_md5` 被当作强校验且引擎拒绝，需要进一步确认是否有开关；
- 贴图仍缺（见 §5.3），模型会是白模。

---

## 4. 跨版本 blk 重编码（2.62 的 blk 不能直接复制！）

### 4.1 现象

2.62 的单位 blk 是 `FAT_ZST` 二进制格式（`05 28 b5 2f fd` 开头 = 版本号 0x05 + zstd 帧）。
**它的解压依赖「归档级字典」**——`wtlib.dec(raw, arch)` 里对 `FAT_ZST` 调
`compose_partial_fat_zst(st, arch.dctx)`（`E:\DSH\_wt\WTModTool\wtlib.py:299` 起）。
把 2.62 的字节原样塞进 2.61 归档，用 2.61 的字典去解，会得到**乱码**。
（实测：一条本该是 `"model":t = "j_35"` 的 blk，解出来是
`american_parking_sign_wood_a_destr_phobj`。）

### 4.2 正确流程

```python
# 用【源归档】打开并解码
dev = W.Package("dev", str(DEV / "aces.vromfs.bin")); dev.open()
tree = dev.load(rel)                 # 用 2.62 的 dctx 正确解码
enc  = W.enc(tree)                   # 重编码成自包含 FAT 容器（0x01 开头，无字典）
diffs = W.roundtrip_diffs(tree, enc) # 验证无损
# 只允许 -0 / 0 这类浮点符号零差异
```

本次 6 个文件的实测：只有 `j_35` 单位 blk 有 **2 处 `-0.0` → `0.0` 的无害差异**，
其余 0 差异。重编码后体积会变大（5,210 → 45,701 B），这是正常的（未压缩）。

### 4.3 写进归档用 `fast_repack` 的字节通道

`wtlib.fast_repack(arch, edited)`（`wtlib.py:379`）**支持 `edited[rel] = bytes`**，
直接注入原始字节、不经过「tree→enc」的往返，最安全；且会自动补进
`arch.info_map` 里没有的**新成员**（`wtlib.py:422-432`）。
装机统一走 `wtlib.Installer`（`wtlib.py:1289`，`_build` 在 1352、`_install` 在 1507），
它会做 digest 自检 + 备份 + 事务化替换 + 七项完整性。

> ⚠️ **Package 的 key 必须叫 `aces` / `char` / `lang`**：`Installer` 用 package key 当
> manifest 的键写（`acesSHA256` / `charSHA256` / `langSHA256`）。我为了省事把 char 包
> 命名成 `c261`，结果写了 `c261SHA256`，`charSHA256` 没更新 → `Check-ClientIntegrity`
> 报 `[不符] client\char.vromfs.bin`。

---

## 5. 2.62 → 2.61 移植可行性（实测数据）

### 5.1 兼容性证据

| 检查 | 结论 |
|---|---|
| blk 容器格式 | 两版**字节相同**（`05 28 b5 2f fd`）→ 重编码后可搬 |
| 单位 blk 顶层字段 | 2.61 归档 3,799 个单位 blk 解析出 **608 个**顶层字段全集；53 台 2.62 新单位里**只有 16 个字段**是全库没有的 |
| 陆战新车 | `cn_vn_20` / `fr_vbci_philoctetes` / `germ_leopard_1a3` / `cn_t_34_85_tpo_50` / `it_c1_ariete_hitfact_mk2` / `jp_mmpm` / `us_himag` / `us_m1134` / `ussr_ural_4320` —— **新增顶层字段数 = 0** |
| 飞行模型 | `f_35a` / `j_35` / `j_15` / `su_35s` / `p_35a` 的 `fm/*.blk` 相对 2.61 的 171 个 fm 字段，**新增 0** |
| 引擎容忍度 | 2.61 自己的 608 个字段里有 **162 个（27%）**在 `aces.exe` 里**搜不到字面量**（`Engine0..N`、`FuelTankFireParams0..15` 这类运行时拼名的），游戏照跑 → **未知字段不会崩** |
| 2.62 独有引擎名 | 只有 5 类：`hmdHmdsGen3`、`ilsVHud`（reactiveGui 航电脚本）、`implosionFx`（潜艇）、`tireTrackType/oneTireTrackPerSide/tireTrackWidth`（压痕）、`animParamsBySyncTime` |
| **不是**新字段 | `radarCrossSectionAspectMultFront/Rear/Side` 与 `hasAutomaticBayDoor` **2.61 单位里本来就在用**，两版 exe 都有这两个字符串 |

日志里能把这一切一次看全，关键词：`aircrafts/`、`grp_hdr`、`load_resource_failed`、`FATAL`。

### 5.2 分级

| 档 | 含义 | 例子 |
|---|---|---|
| **A** | 结构完全兼容，直接搬 | 全部正经陆战新车、`j_35`/`j_15`/`su_35s`、多数新舰船 |
| **B** | 能搬但要降级（删/忽略个别字段） | F-35 全家（`hmdHmdsGen3`/`ilsVHud`/`mfdCamF35Targeting`/`hasAutomaticBayDoor0..3`）、潜艇（`implosionFx`）、轮式车（`tireTrack*`） |
| **C** | 依赖 2.62 独有引擎能力 | **整车级 0 台**；只有「功能级不可用」（HMD Gen3 面板、ILS 虚拟 HUD、内爆特效、压痕） |

### 5.3 三档交付（「没有贴图能植到什么程度」）

| 档 | 搬什么 | 效果 | 体积量级 |
|---|---|---|---|
| **L1** | 只有 blk（aces 里 5~57 个文件） | 科技树/商店出现、能买、能进机库（无模型）、能出击 | < 0.1 MB |
| **L2**（推荐先做） | + `.grp` 模型 | 3D 能显示、能飞能打；**贴图白模/占位** | 1~14 MB（落到共享大包时要 264 MB） |
| **L3** | + `.dxp.bin` 贴图 | 完整外观 | +1~137 MB |

缺贴图**预期不致命**：两版 `aces.exe` 里都有 `can not load texture` / `texture not found` /
`stub texture` 兜底字符串；而缺 blk 是 `BLK not found` 抛异常级别。二者严重度不同。

贴图是 **bundle 粒度**（例如 `aircrafts/usa_air_bq.dxp.bin` 137 MB、`tanks/cn_gm_bq.dxp.bin` 71 MB），
想拿一台车的贴图通常要整包替换，或者自己写 dxp 重打包器（工具目前没有）。

### 5.4 一个具体案例的依赖账（j_35）

```
单位 blk 5,210 B（93 个顶层字段，model=j_35，fmFile=fm/j_35.blk，type=typeFighter）
引用闭包：26 个 blk，2.61 缺 5 个：
  gamedata/flightmodels/weaponpresets/j_35_default.blk     49 B
  gamedata/flightmodels/weaponpresets/j_35_pl12a.blk       42 B
  gamedata/sensors/cn_klj_j35.blk                       6,214 B
  gamedata/weapons/rocketguns/cn_pl10_default.blk        1,965 B
  (+ gamedata/flightmodels/fm/j_35.blk 2,736 B —— 这条来自 fmFile，不在 blk 引用闭包里，别漏)
模型：air.grp 里 5 个资源 + aircraft_logic.grp 里 1 个，合计 12.46 MB
char：wpcost 65 字段 / weapons 6 键 / modifications 13 条；unittags 7 字段
```

⚠️ Mod 路由的 `nativeFiles` **只允许** `gamedata/weapons/mod_<modid>/` 前缀
（`backend\mod_loader.py:429-439`），所以 `fm/`、`weaponpresets/`、`sensors/` **没法**通过
mod 包附带 —— 这是「飞机走 mod 路由还必须额外注入 aces」的原因。

---

## 6. 踩过的坑（带证据）

### 坑 1：手写 `vehicles.json` 用旧 schema → 整个包加载失败

`mod_loader.py` 的 `allowed` 白名单（`backend\mod_loader.py:329` 附近）在 0.9.5+ 里是：

```
{id, base, displayName, silver, research, battleRating, rank, nativeFile,
 extraModules, removeModules, moduleEconomy, techTreeBeside, techTreeFolderWith,
 exclusiveText, previousUnit, newReleaseBadge, addModifications, bulletsIconParams, economySource}
```

**没有 `country` / `gold` / `shopAnchor`**。我手写了一条带 `country`+`gold` 的条目，
结果 `unknown field` → **整个 wt_cross_nation 包 0 台载具加载**（`loaded` 里直接没有它），
连带 aces 重建把之前所有跨国载具的 blk 一起丢掉。

**正确做法**：永远走渲染器 —— `server.py::_cross_mod_render`（`server.py:3121`）
配 `MOD_FIELDS_095` / `MOD_FIELDS_COMMON`（`server.py:2768`）自动切 schema；
`_cross_mod_save`（`server.py:3236`）在落盘前还会强删 legacy 键（`server.py:3261-3272`）。

### 坑 2：单位 blk 丢了，但 char 还在宣传它 → FATAL

```
52.53 [E] File not found: 'gamedata/flightModels/mod_wt_cross_nation_j_35_china.blk'
52.53 [F] FATAL ERROR:
```

原因链：我把 J-35 的依赖注入 aces（08:35）→ 另一个 agent 的重建用「base + Mod overlay」
重拼 aces，**注入的成员全丢** → 但 char 里的 `wpcost`/`unittags` 和 registry 条目还在
→ 商店/机库预取仍然去要单位 blk → FATAL。

**教训**：这三者必须**要么都有、要么都没有**：
`Mod/vehicles.json` 条目 ↔ aces 里的 `<modid>.blk` ↔ char 里的 `wpcost[modid]`。
撤一台车时，**先撤 char/registry 再撤 aces**，否则就是 FATAL。

### 坑 3：`entries[].realResId` 保留原索引 → 格式非法

从 air.grp 抽资源做独立包时，我保留了原来的 `realResId`（183..187）。
原生规则是**包内稠密 0..N-1**（对照 `bf_109b_2.grp`：`real=0x0000..0x0004`）。
同时 `resData[].off2` 我写成了相对值（0x6A < dataStart），而原生要求**绝对偏移**。

### 坑 4：`resData` 按 class 排序 —— 错误假设

我曾把 `resData` 按「模型→动画→骨架→动画树→角色」重排。实测 2.62 `air.grp`
是交错的（`0xB4,0xB4,0x56,0xB4,0x56,...`），**没有按 class 排序**。
`resId` 才是查找键，顺序不该乱动。

### 坑 5：构建锁竞争导致「启动失败」但不是崩溃

```
File "tools\rebuild_mod_resources.py", line 40, in build_lock
    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
PermissionError: [Errno 13] Permission denied
```

当 `manifest.modsFingerprint != registry.fingerprint`（`tools\rebuild_mod_resources.py:147`）
时，**每次启动都会尝试重建**；此时若另一个进程正持有
`work\mod-runtime\resource-build.lock`（`rebuild_mod_resources.py:31-45`），
启动器直接 `Exit 1`，**引擎根本没启动**（表现为：没有新 clog）。

**判断口诀**：没有新 `.clog` = 启动器阶段失败（锁/哈希/清单）；有新 `.clog` = 引擎阶段。

### 坑 6：`server.py::_cross_mod_ensure_alias` 的 NameError

`server.py:3066` 用了 `copy.deepcopy`，但模块级没有 `import copy` ——
「新建别名」这条分支从没被跑过。绕过办法：进程里 `server.copy = copy`（不改他的文件）。
另：别名 `alias = src + "_modbase"` 是**全局唯一**的，`j_10c_modbase` 可能早已存在且
`country_usa`（别的跨国克隆留下的），直接复用会静默串国。建议别名带目标国。

---

## 7. 工具链函数索引（照抄用）

| 用途 | 位置 |
|---|---|
| blk 解码（按归档字典） | `wtlib.py:299` `dec(raw, arch)` |
| blk 编码（FAT，自包含） | `wtlib.py` `enc(tree)` |
| 往返无损校验 | `wtlib.py` `roundtrip_diffs(tree, bytes)` |
| vromfs 内存重打包（支持 bytes/新成员） | `wtlib.py:379` `fast_repack` |
| 事务化装机（备份/原子替换/清单/完整性） | `wtlib.py:1289` `Installer`（`_build` 1352 / `_install` 1507） |
| 老式整包会话 | `wtlib.py:5092` `Session` |
| GRP2 读 | `grp.py` `TankGrp(path)`：`.entries` `.names` `.resDataNum` `.raw(e)` `.entry(name)` `.resource(name)` `.resolve` |
| GRP2 写（**只适合同形状重建**） | `grpwrite.py` `read_entries` / `write_grp`（`write_grp` 原样带 `resData`，跨包拼装会错） |
| 模型包定位 | `grp.py` `find_grp(unit, model)`（先文件名、再资源名索引） |
| clog 解密 | `tools\decode_probe_logs.py --latest`，key 在 `work\clog-decrypter-reference.py` |
| 完整性 7 项 | `Check-ClientIntegrity.ps1`（5 个文件 + cefprocess + base aces） |
| 重建 mod 资源 | `tools\Sync-ModResources.ps1` → `tools\rebuild_mod_resources.py` |
| 跨国条目渲染 | `server.py:3121` `_cross_mod_render` / `server.py:3236` `_cross_mod_save` |
| 别名 | `server.py:3038` `_cross_mod_ensure_alias` |
| char 母体克隆 | `server.py:3081` `_cross_mod_sync_char` |

本次用到的探测/验证脚本（都在 `E:\DSH\_wt\WTModTool\`）：
`_m5_index.py`（找索引）、`_m6_respacks.py`（解析 respacks）、`_m8_cache.py`（cache 格式）、
`_m9_apply_grphdr.py`（登记）、`_n2_cachecheck.py`（规则抽样验证）、
`_q1_devcmp.py`（测试服对照）、`_r1_airgrp_build.py`（离线重建 + 逐资源 md5）、
`_n1_logscan.py` / `_n3_crash.py`（日志扫描）。

---

## 8. 如果再来一次，我会怎么做

按优先级，把「会被推翻的假设」和「已验证的事实」分开：

1. **先找到「正确答案」，再动手。** 这次最有价值的一步不是写代码，而是打开
   `grp_hdr.vromfs.bin` 看到 `respacks.blk` —— 在此之前我对「引擎怎么找模型」全是猜的
   （还猜错过一次：以为跨包扫描，其实要登记）。**新载具类型第一次上手时，
   第一步永远是去归档里找索引/清单，而不是先改文件。**

2. **拿测试服的同类资源当基准做差分，而不是从老版本反推。** 2.62 里有能跑的 J-35，
   它的 `air.grp` 条目、`grpcache`、`hash_md5` 就是标准答案；用「与 2.62 逐字段对照」
   替代「从 2.61 原生包归纳规则」，能少走两次弯路（realResId、resData 排序都是这么错的）。

3. **先做离线重建，再碰真机。** `work/_j35-airgrp-test/` 这套流程（重建 → 逐资源 md5 →
   格式不变量自检）一个字节都没改游戏，却把「追加是否可行」彻底钉死。
   **任何要改 >10 MB 二进制结构的事，都先离线重建 + 逐字节校验。**

4. **A 层和 B/C 层要成对地增、成对地删。** 撤一台车时，
   `Mod/vehicles.json` 条目、aces 的单位 blk、char 的 wpcost/unittags 必须一起撤；
   只撤一半 = FATAL。反过来，装的时候也要一次装全，别指望「先装 blk 再补 char」。

5. **写 manifest 时 Package 的 key 只能是 `aces`/`char`/`lang`。** 名字写错 → 清单键写错 →
   完整性报 `[不符]`，排查起来像「文件坏了」，其实只是键名。

6. **每次改容器都先确认「有没有别人的进程在重建」。** 启动器因为抢不到构建锁而 `Exit 1`
   很容易被误判成「游戏崩了」。口诀：**没有新 clog = 启动器阶段；有新 clog = 引擎阶段。**

7. **对引擎行为的每个断言都标「已验证/未验证」。** 这次最后卡住的其实只剩一个未验证点：
   「引擎是否接受一次 `grp_hdr` 改动」。在拿到那一次干净启动之前，
   任何「所以这条路通/不通」的说法都是猜的 —— 文档里要写清楚，否则下一次会被自己的旧结论带偏。

8. **changelog 里写「怎么回滚」，比写「做了什么」更重要。** 这次能安全退回来，
   靠的是每次改动前都把 aces / char / lang / client-build.json / base aces 备份到
   **工具目录**（不是游戏目录），以及每一步都记下「回滚要恢复哪几个文件 + 要不要重跑重建」。

---

## mod_loader 校验规则与命名约束（2026-12-06 实测）

### ① 载具 id 规则：`mod_<模组id>_<载具>`，**总长 ≤ 48 字符**

- 超限 = **整包拒载**（`prepare_mods` 只打印汇总 `errors: 1`，看不到原因）
- 详细拒载原文在：`work/mod-runtime/registry.json` → `"report": [{id, error, ...}]`
  （`mod_loader.prepare()` 把每条 `error` 写进 registry，`prepare_mods.py` 只 sum 成 errors 计数）
- 实例：`mod_wt_newvehicles_fr_destroyer_jurien_de_la_graviere_class_duchaffault` = 72 字符
  → 报 `'载具 id 必须以 mod_模组id_ 开头，最长 48 位'`。前缀 `mod_wt_newvehicles_` 已占 20，
  **载具段最多 28 字符**。

### ② 改名（缩短 id）必须**同步 4 处**，否则必有一处对不上

```
1) mod_entries.json 的 id / nativeFile 文件名
2) payload/units/<id>.blk 文件名
3) manifest.units[].aces 路径（gamedata/flightmodels/<id>.blk）
4) payload/data/char_wpcost.bin、char_unittags.bin、lang_rows.txt 的键名
```
本次只改 1)+2)+3) 时，char 校验报 `char wpcost 33/41`；补上 4) 才到 40/41。

### ③ `mod.json` 必需字段

```json
{ "apiVersion": 1, "id": "<目录名>", "name": "...", "version": "1.0.0",
  "description": "...", "defaultEnabled": true, "vehicles": "vehicles.json" }
```
- 缺 `apiVersion` → 直接拒（`不支持的模组 API 版本（当前为 1）`）
- 缺 `vehicles` → 读不到载具列表
- `"enabled"` 不是合法键，正确键是 **`defaultEnabled`**

### ④ 打包分发包必须排除 `backup/` 与 `work/`

安装器在包目录里生成 `backup/<时间戳>/`（每份 ~700 MB，保留 8 份 ≈ 6 GB）。
`Compress-Archive -Path 包\*` 会把它一起打进去 → **zip 从 692 MB 膨胀到 6.3 GB**。
打包时只取：脚本 + README + `lib/` + `payload/`。

---

## 飞行模型引擎结构（FM 引擎台数判据，2026-12-06 实测）

> 触发：F-15EX 双发被数成 1 台。全库 14381 个 `gamedata/flightmodels/fm/*.blk` 扫描实证。

### ① FM 引擎两种结构

| 结构 | 形态 | 例子 |
|---|---|---|
| 直连式 | `Engine0/Engine1/…/Main` 里**直接有 Power/RPMNom/ThrustMax** | bf-109z、mi_24a、uh_1b、ah_1g |
| 类型式 | `EngineN` 只是「挂载槽」：`Type:i` 指向 EngineTypeN 序号 + `Main{FuelSystemNum}`（**无 Power**）+ `Nozzle0`（喷口，ThrustMax=2.14744e9 是哨兵值）；真实数据在 `EngineTypeN/Main{Type,Power,Thrust,…}` | f_15ex、b_66b、tu_14t、me_264、ah_64a |

类型式里 `EngineN.Main` 只有 `FuelSystemNum`（油箱组号），所以「EngineN/Main 有 Power」只能识别直连式；
类型式必须去读 `EngineTypeN`。

### ② 引擎数判据：数 `EngineN.Type → EngineTypeN.Booster != true` 的实例数

- `EngineTypeN` 顶层有 `Booster:b` 布尔。**`Booster=true` = RATO/JATO 助推器**，不是真引擎：
  - b_66b：14 个 EngineN = 2 喷气（Engine0/1→Type0 Jet）+ **12 助推**（Engine2..13→Type1 Rocket）
  - tu_14t：6 个 = 2 喷气（Engine0/1→Type0/1 Jet）+ **4 助推**（Engine2..5→Type2..5 Rocket）
  - me_264：10 个 = 4 活塞（Engine0..3→Type0 Inline）+ **6 助推**（Engine4..9→Type1 Rocket）
- **`Main.Type='Rocket'` 不能当判据**：bi / me-163b / me-163b-0 三架真火箭机是 `Rocket + Booster=false`，
  用 Type 判会误伤成 0 台。`Booster` 才是语义正确的字段。
- 全库 `EngineTypeN.Main.Type` 分布：Inline 323 / Jet 410 / Radial 461 / TurboProp 55（全 `Booster=false`）；
  Rocket 30 = 27 助推（true）+ 3 火箭机（false）。
- 旧逻辑两个坑：
  - `len(types)`（EngineTypeN 数）错在「双发共用同一 EngineType0」：f_15ex 2 台 → len=1
  - `len(EngineN)` 错在把助推器也算进去：b_66b 会数成 14

### ③ 验证矩阵（改后 `/api/air` 实测回读）

| 机型 | 期望 | 实测 |
|---|---|---|
| f_15ex / j_15 / su_35s / f_15e / f_15ia | 2 | 2 ✅（2 个 EngineN → EngineType0，srcName 都 EngineType0） |
| b_66b | 2 | 2 ✅（2 喷气，排除 12 助推） |
| tu_14t | 2 | 2 ✅（2 喷气 EngineType0/1，排除 4 助推） |
| me_264 | 4 | 4 ✅（4 活塞，排除 6 助推） |
| bi / me-163b | 1 | 1 ✅（Booster=false 不误伤） |
| ah_64a / ka_50 | 2 | 2 ✅（直升机同规则；mi_24a 等走直连式分支） |
| f_35a | 1 | ⚠️ 0 —— 见⑤遗留坑（fmFile 脏数据，与本判据无关） |

### ④ 雷达与引擎数**无耦合**（两个文件、两个 API）

- 雷达：`/api/avionics/<unit>` → `avionics.report` → 读 **unit blk**（`gamedata/flightmodels/<unit>.blk`）的 `sensors` 块。
- 引擎：`/api/air/<unit>` → `_air_engines` → 读 **fm blk**（`gamedata/flightmodels/fm/<unit>.blk`，经 `fmFile` 定位）。

代码里没有「按引擎数循环读雷达」的路径；F-15EX 雷达实测读得出（`us_an_apg_82_v_1` / AN/APG-63）。
「雷达读不出」是独立问题或误判，**修引擎数不需要动雷达**。

### ⑤ 代码位置与遗留坑

- 判据实现在 `server.py` `_air_engines`（~7205-7280，类型式分支）。
- `Booster` 读取要 `bool(getattr(b, "value", b))`：本构建 `blk.types.Bool/Int` 是 `int` 子类、无 `.value`
  属性，`getattr(..., default)` 原样返回，`bool(Bool(0))=False / bool(Bool(1))=True`；字段缺失时 None→False（默认非助推器，安全）。
- **遗留坑（独立数据问题，已修）**：部分空战 unit blk 的顶层 `fmFile` 被写坏成随机值
  （weaponPresets 路径 / 贴图名 / 炸弹名），`air_fm_rel` 原逻辑信任并命中它 → `/api/air` 读到 0 引擎。
  详见下面「⑥ fmFile 脏数据」。

### ⑥ fmFile 脏数据（2026-12-06 实测 + 已修）

**现象**：`/api/air/f_35a` 读到 0 引擎，因 unit blk 顶层 `fmFile` = `gamedata/flightModels/weaponPresets/sb2u_2_100lbs.blk`（武器预设，不是 FM）。

**源头**：2.62 dev（`E:\WarThunderDev`）原始 f_35a 的 fmFile = `fm/f_35a.blk`（正确）；Mod native
（`Mod/wt_newvehicles/native/f_35a.blk`）也正确；**只有离线 aces（client + base 双份）被写坏**。
即脏数据是「往 2.61 aces 注入 2.62 blk」时引入的（与知识库 §4.1 跨版本字典解错同源——字符串字段被随机串替换）。

**全库扫描（离线 2.61）**：17 台脏 = **13 台我们的新/跨国载具** + 4 台 2.62 继承的良性项
（3 台 f_16a_block_* 只是 fmFile 少写 `.blk` 扩展名，`air_fm_rel` 已自动补；1 台 dji_mavic_2 无人机）。
13 台正确值（来自 Mod native）：f_35a/f_35a_finland/germany/italy/japan/netherlands/raaf/f_35i_adir → `fm/f_35a.blk`；
j_15 → `fm/j_15.blk`；j_35 → `fm/j_35.blk`；su_35s → `fm/su_35s.blk`；
f_16bm_indonesia → `fm/f_16bm_indonesia.blk`；mig_29m2_egypt → `fm/mig_29m2.blk`（共享母体 FM）。

**修法（B 治本 + A 补数据）**：
- B：`server.py` 加 `_fm_has_engine(rel)`（顶层有 Engine/EngineType/Propeller/Transmission 键才算 FM），
  `air_fm_rel` 每个候选都要求「像 FM」否则继续回退 `fm/<unit>.blk` → `<unit>.blk`。
- A：写脚本把 13 台的 fmFile 改回正确值，走 `wtlib.Installer` 双写 client + base aces + 更新清单。
  坑：j_35.blk 有 2 处 `-0.0` 会被序列化往返校验拒绝（见 §4.2 无害差异），改前先对树做 `-0.0 → 0.0` 归一化。

**修后实测**：f_35a=1、j_35=2（双发，正确）、mig_29m2_egypt=2、f_16bm_indonesia=1、
f_35a_finland/f_35i_adir=1，全部回读正确。

> **副作用核实（2026-12-07）**：A 部分的「13 台整份替换、体积暴涨」**不是 bug**——是把 13 台 unit blk 重编码成 0x01 自包含 FAT 的正常结果（实测 .next 里 13 台全 0x01，49~119 KB，原 2.62 是 5~10 KB，约 10 倍）；fmFile 13 台全部正确（fm/<unit>.blk），内容无损、可解。体积增长对 20 MB 的 aces 归档可忽略。

## grpcache 长度铁律（2026-12-06 实测：装 40 台包后游戏崩）

### 症状
装 40 台新载具包后启动游戏 FATAL：
```
GRSS Corrupt file: fullDataSize=222076, filesz=218762
FATAL ERROR: gameResSystem.cpp,564:
Corrupt file 'client/content/base/res/aces.grpcache.bin'
`
启动器 exit code 1。

### 根因
install_worker.py 的 egister_packs() 重算 grpcache 时写成：
`python
blob = h.member_bytes(cname)
h.edited[cname] = f.read_bytes()[:len(blob)]   # ← 用「旧 cache 的长度」截断新 grp
`
新 grp 的 resData 大小和旧的不同 → cache 截短 → 游戏判定 Corrupt。

### 正确规则（2026-12-07 实测修正：不是 u32@0x08）
**cache == grp[: dataStart + max(off2_rel) + 8]**（cache 就是 grp 的前缀；长度 = dataStart + 所有 off2≥dataStart 的 (off2-dataStart) 最大值 + 8）。
- `dataStart = u32@0x04 + 8`；`resData` @0x30，每行 24B（off2 在 +8 处）。
- ⚠️ **不能用 `u32@0x08`**：实测 aces.grp 的 u32@0x08=218746，正确 cache=218762，差 **16 字节**（= maxrel-8）。
- 更不能照抄「旧 cache 的 len」截断（bug 根源）。

### 修法
```python
def _grp_cache_len(path):
    with open(path, "rb") as fh:
        head = fh.read(0x40)
    data_start = struct.unpack_from("<I", head, 0x04)[0] + 8
    res_data_off, res_data_num = struct.unpack_from("<2I", head, 0x30)
    maxrel = 0
    with open(path, "rb") as fh:
        fh.seek(res_data_off); rd = fh.read(res_data_num * 24)
    for i in range(res_data_num):
        off2 = struct.unpack_from("<I", rd, i * 24 + 8)[0]
        if off2 >= data_start:
            maxrel = max(maxrel, off2 - data_start)
    return data_start + maxrel + 8
# register_packs 里：
clen = _grp_cache_len(f)
h.edited[cname] = f.read_bytes()[:clen]
```

### 验证
```python
import struct, wtlib as W
cl = _grp_cache_len(r'...\aces.grp')   # 必须 = 当前 grpcache 长度
h = W.Package('grp', r'...\grp_hdr.vromfs.bin'); h.open()
live = {x.lower():x for x in h.paths()}
cur = len(h.member_bytes(live['aces.grpcache.bin']))
assert cur == cl   # 必须相等
```

### 涉及
- install_worker.py egister_packs() + 新增 _grp_cache_len()
- grp.py 头部注释：0x04 dataStartOfs-8 / 0x08 dataStartOfs-4 / resData 0x18 字节

---

## Mod 载具折进科技树（2026-12-06 实测 + 已修）

### 问题
Mod 载具（wt_newvehicles 40 + wt_cross_nation 14）不在 char 的 `shop.blk` 里 → 工具
`shop_tree()` 算不出格子 → 科技树视图没连线、只出现在列表视图（`/api/units`），
不在科技树视图（`/api/techtree` 的 cells）。

### 游戏侧机制
`backend/mod_loader.py` + 客户端 `modregistry.nut` 在**运行时** overlay 进 shop.blk
（`get_shop_blk` 把条目塞进 `<country>/<shopGroup>` 的 range，`techTreeFolderWith`/`techTreeBeside`
决定树位），但工具读的是**原版** `char.vromfs.bin/config/shop.blk`，没跑这份 overlay → 看不到 Mod 载具。

### 修法
- `server.py::Store._mod_tree_fold()`：读 `Mod/*/vehicles.json`，取 `techTreeFolderWith` /
  `techTreeBeside` / `previousUnit` → `{锚点(lower): [{id, rank}]}`。
- `_build_techtree()`：在 `raw = self.shop_tree()` 之后，把 Mod 载具 append 进锚点 node 的
  `children`（**纯内存 raw，不写 char，重启即还原**）。

### 折叠变体兜底
顶层找不到锚点时，在 raw 里找「含该 id 作为 child 的组」→ 折进父组；仍找不到才跳过 + note。
实测 4 台（us_m1a2_sep_abrams / f_16a_block_10 / jp_cruiser_furutaka / germ_marder_1a1）都是
折叠变体，靠这个兜底折进了各自父组（如 f_16a_block_10 → f_16_group），54 台一台没漏。

### 实测数据（改前 → 改后）
| 指标 | 改前 | 改后 |
|---|---|---|
| cells（格子数） | 2875 | 2875（布局零偏移） |
| lines（连线数） | 2666 | 2666（连线不动） |
| groupCells（折叠组） | 402 | 431（+29 = 29 台锚点单卡变折叠组） |
| groupChildren（折叠成员） | 865 | 919（+54 = 54 台 Mod 载具全折入） |

### 验证命令
`/api/techtree` 回读，统计各 type 的 `cells`/`lines` 数量，以及 `cells[].group`（组）与
`cells[].children`（折叠成员）——对比改前改后。

### 前端
折叠子载具用**注册 id**（`mod_wt_newvehicles_f_35a`），前端 `nodeUnit()` 靠 `/api/units` 里
同名的 `mod_*` 条目映射出名字（catalog 里 display id 与 `mod_*` 注册 id 都在，两者都有）。
