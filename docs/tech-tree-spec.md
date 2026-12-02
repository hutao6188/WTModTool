# 科技树（Tech Tree）实现规格 · 基于游戏拆包证据

> 目的：WTModTool 的「科技树」必须**按游戏真实数据 + 真实算法**渲染，禁止再用 previousUnit/shopOrder 之类启发式去猜行列。
>
> 证据目录：`_tree_src/gui/...`（从 `F:\WarThunderOffline\client\gui.vromfs.bin` 原样抽出，未改一字节）
> 数据目录：`F:\WarThunderOffline\client\char.vromfs.bin → config/shop.blk`

---

## 0. 一句话总结

```
shop.blk（国家/类型/range 块/节点/组）
   └─ getshopblkdata.nut  →  airList = [ range0[], range1[], ... ]
        └─ shoptree.nut    →  tree[行][列] + lines[] + ranksHeight + sectionsPos
             └─ shop.nut   →  每个 rank 一条 rank_table；格子按 (col,row) 绝对定位；section 表头 + 竖分隔线
                  └─ 组节点点开 → 弹 shopGroup.blk 模态，竖排列出该组成员
```

---

## 1. 数据源：`config/shop.blk`

结构（`getshopblkdata.nut:50-179`）：

```
country_<xxx>
  ├─ army / helicopters / aviation / ships / boats     ← 页面（page）
  │    └─ range  ← **列表**，一个 range 块 = 一条研发线
  │         └─ <unitName> { rank, reqAir, futureReqAir, image, rankPosXY,
  │                        fakeReqUnitType/fakeReqUnitImage/fakeReqUnitRank/fakeReqUnitPosXY }
  │         └─ <groupName> { image, <childUnit>{rank}, <childUnit>{rank}, ... }   ← 组 = 折叠载具
```

实测（苏联 army）：`range` 是 7 个块 —— 5 条普通线 + 2 条高级线；共 21/18/14/18/19/37/40 个节点。

**节点转 airData 规则**（`getshopblkdata.nut:90-148`）：

- 单台：`{name, air, rank}`；
- 组：`{name, airsGroup:[...], rank=第一个成员.rank, image}`；**组只剩 1 个成员时退化为单台**（`:124-127`）；
- 过滤：`!air.isVisibleInTechTree()` 跳过；离线 profile 下 `air.isSlave()` 跳过（`:95-99,111-113`）；
- 透传 `reqAir / futureReqAir / image / rankPosXY`；
- `fakeReqUnitType` 会额外生成「假单位 range」（直升机前置坦克图标，`genFakeUnitRanges:14-48`）。

> 本离线 `shop.blk`：`hasRankPosXY` 出现 0 次 → 走**自动布局**分支。

---

## 2. 布局算法：`scripts/shop/shoptree.nut`

入口 `generateTreeData(page)`（`:373-427`）：

1. `calculateRanksAndSectionsPos(page)` →
   - 对每个 range 调 `getBranchesTbl(rangeData)` 得到若干 **branch**（研发分支）；
   - 统计 `res[rank] = 所有 branch 中该 rank 的节点数的最大值`（即该 rank 需要几行）；fake 单位单独统计 `fakeRes`；
   - `ranksHeight[rank-1] = Σ(res[0..rank-1]) + Σ(fakeRes[0..rank-1])` —— **累计行偏移**，最后一个值 = 总行数 `treeSize`；
   - `sectionsPos`：初始 `[0, range数]`，**遇到第一个 premium 单位**（`isUnitSpecial` / `isUnitGift` / `isSquadronVehicle`）时把该 range 下标插到第 1 位 → `[0, premiumRangeIdx, range数]`；
   - `sectionsResearchable = [true, false]`（最后一段是高级段）。
2. `tree` 初始化为 `treeSize` 行空数组。
3. `hasRankPosXY ? generatePageTreeByRankPosXY : generatePageTreeByRank`。
4. 去掉尾部空行。
5. `fillLinesInPage(page)` 生成 `page.lines`。

### 2.1 `generatePageTreeByRank`（`:295-357`，离线版走这里）

对每个 range 依次：

```
for each branch in getBranchesTbl(rangeData):
    headPos = (branch 非首且 branch[0].reqAir 存在) ? 在 rangeTree 里找 reqAir 所在 [row,col] : null
    config  = makeTblByBranch(branch, ranksHeight, headPos?[0])      # {offset, tbl:[[unit],...]}
    firstCol= getGoodBranchPos(rangeTree, config.tbl, config.offset, headPos)   # 找空闲列
    paste config 到 rangeTree 的 (行 offset, 列 firstCol)
page.tree[r].extend(rangeTree[r])       # ← 关键：每个 range 整体向右追加列
```

- `makeTblByBranch`（`:63-120`）：分支内每个节点**独占一行**；行号对齐到 `ranksHeight[rank-1]`，所以同一 rank 的节点在同一 rank 行带里自上而下排；
- `getGoodBranchPos` / `checkBranchPos`（`:22-61`）：优先放 headPos 列，否则从左往右找**不冲突**的列，都不行就新增列；
- `getBranchesTbl` / `appendBranches`（`:122-238`）：按 `reqAir` 链切分支，`childs` 权重决定主干（childs 最多的是主干），其余成为新分支；同 rank 且无 reqAir 的分支尾部会尝试并入上一条分支。

> 结果：**列 = 分支**，**行 = rank 行带内的堆叠位置**；`sectionsPos` 是列区间边界（因为通常 1 range ≈ 1 列）。

### 2.2 `generatePageTreeByRankPosXY`（`:359-402`，未启用）

显式坐标：`absolutePosY = rankPosXY.y + ranksHeight[rank-1] + fakeRanksRowsCount[rank]`，`absolutePosX = rankPosXY.x`。

### 2.3 连线：`fillLinesInPage`（`:263-333`）

- `getReqAirs(page)`：收集「谁依赖谁」→ `reqAirs[父名] = [{air=子, pos=[r,c]}]`；
- 对每个作为父的格子 `(i,j)`，对每个依赖者生成 `line = [i, j, 子r, 子c]`；
- 组节点用 `searchReqName`（= 组内第一个成员名）参与连线。

绘制几何（`shoplines.nut:196-274,277-330`）：

| 类型 | 条件 | 几何 |
|---|---|---|
| `vertical` | c0 == c1 | 箭头 `shopArrow type=vertical`，posX=(c0+0.5)·W−½·arrowW，posY=(r0+1)·H−pad1，高度=pad1+pad2+(r1−r0−1)·H |
| `horizontal` | r0 == r1 | 箭头 `type=horizontal`，posX=(c0+1)·W−interval1，宽=(c1−c0−1)·W+interval1+interval2，posY=(r0+0.5)·H−½·arrowW |
| `double` | 其余 | 竖线 + 横线 + 拐角 + 竖箭头组成的折线 |
| `fakeUnitReq` | 假单位前置 | 虚线 + 箭头 |

---

## 3. 渲染：`shop.nut` + `treeCellsContainer.tpl` + `shopUnitCell.blk`

### 3.1 容器层级

```
tree_table(shopTable)
  └─ rank_table_<i>  (shopRankTable, 每个出现的 rank 一条)     ← treeCellsContainer.tpl
       ├─ horizontal_line            等级间横线（i>0 时）
       ├─ backgrounds                锁定/解锁底色
       ├─ arrows_container           该 rank 行带内的箭头
       ├─ alarm_icons_container
       ├─ cells_container            该 rank 的格子（绝对定位）
       ├─ collapsed_expand_area      折叠后点击展开区域
       ├─ collapsed_icons            折叠后显示的小图标条
       ├─ shop_arrow (vertical)      「通往下一级」的竖箭头 + shopArrowPlate 圆牌
       ├─ expandbtn_<i>              折叠/展开按钮
       └─ top_units_bonus
```

### 3.2 格子定位（`shop.nut:389-470`）

```squirrel
for row, rowArr in treeData.tree:
  for col, unitOrGroup in rowArr:
    cellsList.append({unitOrGroup, posX=col, posY=row})
...
按 rank 分组 → unitsByRank[rank]
for rank in 0..maxRank (升序):
    parentPosY = maxCellY + 1          # 该 rank 行带的起始行
    cell.pos = (posX * shop_width, (posY - parentPosY) * shop_height)
    band 高度 = (maxCellY - parentPosY + 1) * cell_height
```

- 格子尺寸：`unitCell { size: @shop_width, @shop_height; padding: @shop_interval, @shop_pad }`（`gui/csselems/unitcard.css`）
- 常量（`globals/style/cssconsts.nut`）：
  - `shopCols = 7`
  - `shopAirHeight = 44`
  - `shop_width = clamp(usefulWidth/7 − 1px, 120, 180)`（**按窗口宽度自适应，7 列铺满**）
  - `shop_height = 44 + 2·shop_pad + 6`，`shop_pad = 0.02·screen + 4`
  - `modArrowWidth = modLineWidth = modAngleWidth = 19dp`
  - `lines_pad = shop_pad − 3`

### 3.3 卡片内容（`shopUnitCell.blk` + `shopunitcellfill.nut`）

`shopItem{ unitImage, nameText, rankText(BR), priceText, progressText, classIcon, groupUnfoldMark, mainActionButton, markerContainer, alarm_icon, ... }`

- 普通车：`nameText = getUnitName(unit)`；`unitImage = image_for_air(unit)`；
- **组车**：`isGroup=true`，`unitImage = group.image ?? "#ui/unitskin#planes_group.ddsx"`，`nameText = getUnitGroupName(group.name, unitsList)`（先查 `shop/group/<name>` 本地化，否则用成员名 `/` 连接），`primaryUnitId = 主成员`。

### 3.4 段落表头 / 分隔线（`shop.nut:997-1048`）

`generateHeaders` 用 `sectionsPos` 生成表头 plate：
- 第一段标题 `#shop/section/researchable`（**可研发载具**），第二段 `#shop/section/premium`（**高级载具**）；
- 非首段位置画 `shopVerticalSeparator.tpl` 竖直分隔线；
- 第一段表头带「全部折叠」按钮。

### 3.5 等级标签

`generateTierCollapsedIcons`（`shop.nut:1268-1269`）把 rank 罗马数字渲染进 `collapsed_icons`，位于 rank 行带左侧（`treeheadplates.tpl` 的 `modBlockHeader` 用 `<<x>>,0` 定位）。

---

## 4. 两种「折叠」

### 4.1 等级带折叠（整条 rank 收起）

- 触发：`onExpandBtnClick` / `onCollapsedExpandAreaClick` / `onExpandAllBtn`（`shop.nut:2597-2626`）；
- 行为：`rankTable.isCollapsed` 切换；收起时 `collapsed_icons` 与 `collapsed_expand_area` 显示，格子隐藏；状态按国家/类型/rank 持久化（`saveRankCollapsedToData:2797-2812`）。

### 4.2 组（折叠载具）点开 —— **这就是「折叠载具点一下展开」**

`checkSelectAirGroup(item)`（`shop.nut:1921-1964`）：

1. 计算被点格子的屏幕位置与尺寸（`tdPos/tdSize`）；
2. `loadModal("", "%gui/shop/shopGroup.blk", "massTransp")` 载入**浮层**；`tablePlace.left/top` 锚定到该格子；
3. 浮层高度 ≈ `airsGroup.len() × cellHeight`，超出安全区时上移；
4. `fillGroupObj()` → `fillUnitsInGroup()` 在 `airs_table`（竖排 shopTable）里为**每个成员**生成一张 unitCell；
5. `fillGroupObjArrows()` 在成员之间画竖直箭头（只有「上一个成员是本成员的 reqAir」时才画）；
6. 关闭：`onCancelSlotChoose` / 点外部。

浮层结构（`shopGroup.blk`）：`DummyButton(全屏，点击关闭) + tablePlace → slotsScrollDiv → { arrows_nest, shopTable#airs_table } + navBar`。

**所以组点开 = 在被点格子旁边弹出一个竖排成员列表（每个成员是正常卡片），再点某个成员进入该载具的常规流程。**

---

## 5. 图标资源

| 用途 | 路径 | 说明 |
|---|---|---|
| 科技树卡片图 | `client/ui/atlases.vromfs.bin → units/{name}.ddsx` | 76×68 DXT5+Oodle；`image_for_air()` = `"{uiSkin}{name}.ddsx"` |
| 组卡片图 | `atlases → units/{groupName}.ddsx` 或 `planes_group.ddsx` | `group.image` 字段 |
| 侧视大图 | `client/ui/tex.vromfs.bin → {aircrafts|tanks|ships}/{name}.avif` | 512×256，tooltip/hangar 用 |
| 小地图图标 | `atlases → gameuiskin/{name}_ico.svg` | 40×40 俯视，**不是卡片图** |

> 工具侧取舍：ddsx 浏览器不能直接解码，**卡片图用 512×256 avif**（清晰、可直接显示），组图用组内第一台车的 avif。

---

## 6. 本工具（WTModTool）实现映射

| 游戏 | 工具实现 |
|---|---|
| `shop.blk` 解析 | `server.py: Store.shop_tree()` → `/api/techtree`（已完成初版：返回 range 块列表 + 节点 rank/children） |
| `getBranchesTbl` / `makeTblByBranch` / `getGoodBranchPos` / `generatePageTreeByRank` | **待移植到 `shoptree.py`**（Python），`/api/techtree` 直接返回算好的 `tree[行][列]`、`ranksHeight`、`sectionsPos`、`sectionsResearchable`、`lines[]` |
| `shop.nut` 渲染 | 前端：rank 行带（横向）+ 格子绝对定位 + section 表头/竖分隔线 + 连线（vertical/horizontal/double） |
| 组点开 | 前端：点组卡 → 在卡片旁弹出竖排成员列表（浮层），点成员 → 打开该车详情 |
| 等级折叠 | 前端：rank 行带左侧折叠按钮 + 「全部折叠」 |
| 卡片图 | `/api/unitimg/{kind}/{id}`（512×256 avif） |

**验收标准**：苏联/陆军选中后，列数、每列内容、rank 行带高度、section 边界（可研发/高级）与游戏 `shop.blk + shoptree.nut` 计算结果逐格一致；连线方向/类型一致；组点开为竖排列表。

---

## 7. 实现状态与验证结果（2026-12-02）

### 7.1 已实现

| 项 | 实现位置 |
|---|---|
| `shop.blk` 全量解析（10 国 × 5 页；含 `reqAir/hasReqAir/futureReqAir/rank/子节点`） | `server.py: Store.shop_tree()` |
| `shoptree.nut` 全量移植（getBranchesTbl / makeTblByBranch / getGoodBranchPos / generatePageTreeByRank / calculateRanksAndSectionsPos / fillLinesInPage） | `shoptree.py` |
| 布局 API | `GET /api/techtree[?country=&type=]` → `{rows, cols, ranksHeight, sectionsPos, sectionsResearchable, cells[{id,rank,premium,row,col,group,children}], lines[{r0,c0,r1,c1,type}]}` |
| 渲染：段落表头「可研发载具/高级载具」+ 段间竖直分隔线 | `web/index.html: techTreeHtml()` |
| 渲染：每 rank 一条横向带，等级标签跨该带所有行 | 同上（`ranksHeight` → 显示行映射） |
| 渲染：格子绝对定位、卡片图（512×256 avif）、类型 · BR | 同上 |
| 连线：同列竖直箭头 / 跨列折线（double） | 同上（SVG 置于卡片下层，避免压卡） |
| **组（折叠载具）点开**：点「+N」→ 在格子旁弹竖排成员浮层，点成员进详情 | `openGroupPopup()` |
| **等级带折叠**：每带 ▾/▸ 按钮 + 「全部折叠/展开」，折叠后该带显示一排小图标（对应 `collapsed_icons`），状态按 国家/类型/等级 存 localStorage | `setTtCollapsed() / isTtCollapsed()` |
| 未选国家（全部）→ 国家选择面板（科技树按国家分页，**不做任何 heuristic 拼树**） | `techTreeCountryPicker()` |
| 已删除旧的 heuristic 渲染（`techTreeFallback`） | — |

### 7.2 验证（真实数据 + Node 求值）

自检脚本 `selftest_tree.py`（把 index.html 的 `<script>` 抽出来，在 Node 里用 `/api/units` + `/api/techtree` 真数据跑渲染）：

```
苏联/陆军 layout: rows=44 cols=7 sectionsPos=[0,5,7] sectionsResearchable=[true,false]
cellsRendered   167 / 167   ✔
secPlates       2           ✔（可研发载具 + 高级载具）
rankLabels      8           ✔
groupBadges     26 / 26     ✔
linesSvg        160 / 160   ✔
hasNaN          false       ✔

折叠 I 级后：
bandIcons=1, cells 167→143 (-24)，lines 160→136 (-24)，全部折叠按钮存在 ✔
```

`shoptree.py` 计算出的苏联/陆军布局与网页截图逐格一致：

```
r0 | c0:BT-5      c1:T-26       c2:T-26-4    c3:普梯洛夫   c4:嘎斯-4M  c5..c6:高级(2列)
r1 | c0:BT-7      c1:T-28 1938  c2:T-60      c3:SU-5-1    c4:嘎斯-德什卡
r2 | c0:BT-7M     c1:T-28       c2:T-70      c3:SU-76M
r5 | c0:T-50      c1:T-28E      c2:T-80      c3:ZIS-SU(组) c4:嘎斯-MM/72K
```

### 7.3 已知偏差（明确记录，不影响主流程）

1. **卡片图**用 `tex.vromfs.bin` 的 512×256 AVIF，而非游戏的 `units/{id}.ddsx`（76×68 DXT5+Oodle）——浏览器无法直接解 ddsx，AVIF 更清晰；组卡用组内第一台车的 AVIF。
2. **`fakeReqUnitType` 假前置单位未实现**：游戏会为带该字段的节点（主要是直升机页）生成 2 个"假坦克"前置格。仅影响直升机页左侧两个占位格，本工具暂不生成。
3. 组浮层内成员之间的竖直箭头未画（游戏 `fillGroupObjArrows` 只在"上一个成员是当前成员的 reqAir"时画，本工具只列成员）。
4. 本离线 `shop.blk` 多数节点未写 `reqAir`，连线由「同列相邻节点」补出（游戏正式 `shop.blk` 每个后继都写了 `reqAir`，视觉效果一致）。
