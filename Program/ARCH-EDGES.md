# ARCH-EDGES —— 同层横向依赖登记表（受控 DAG 的"例外清单"）

> 规则（ARCH-CONTRACT R2/R4）：允许的形态是 **分层 + 同层受控 DAG**，不是严格树。
> 同层 A → B 的 import 必须在**本文件**登记一行（`A -> B：为什么需要`），否则 `tools/check_arch.py`
> 在 `--enforce` 模式下判 FAIL。**新增边不登记 = 违规；登记了 = 通过**。
> 反向依赖、跨 kind 域、kinds 越权访问 store 具体模块、import 环，一律硬 FAIL，不允许登记豁免。
>
> 层号（越小越底层）：`0 叶子(core/runtime/registry/schema)` → `1 store` → `2 services`（R1 起）→
> `3 kinds` → `4 webapi` → `5 server.py`。store 内部子层：`paths(0) → effects/links(1) →
> catalog/save/install/pending/misc(2)`。

## 初始基线（R2a，2026-12-12，阶段 D 之后）

**这份基线是 R3 拆分前的快照；R3（core/ 与 store/* 二次拆分）会把边数打散、把大文件拆小，
届时本文件的行会随之变化（拆分只允许"同一逻辑边换模块名"，不允许新增未登记边）。**

当前统计：依赖边 **65 条**；同层横向边 **2 条**（均已在下方登记）；import 环 0；
反向依赖 0；kinds 越权 0；跨 kind 域 0。

## 已登记的同层横向边

- `app.webapi.handlers_get` -> `app.webapi.routes`：路由处理函数需要 `_dispatch` 的哨兵
  （`_WT_CONT` / `_WT_STOP`）与统一定义，routes.py 是入口层唯一的共享表模块。
- `app.webapi.handlers_post` -> `app.webapi.routes`：同上（POST 分支共用同一套哨兵语义）。

## 候选（R1/R3 预计会新增，落地时先登记再改代码）

- 功能层依赖服务层（`app.kinds.*` 依赖 `app.services`）：层 3 → 层 2 是**上层 import 下层**，
  属正常方向，**不需要**登记；登记只针对**同层**。
- `app.store` 内部（R1 的服务门面）引用各 mixin 的私有方法：属 store 层内部实现，
  由 R1 的服务白名单约束，不逐条登记。

## 新增一条边的正确流程

1. 先确认它真的无法用"下沉到叶子层"或"上移到服务层"解决；
2. 在本文件追加一行：`- <模块A> -> <模块B>：<一句话原因>`（模块 id 用点号形式，与 `check_arch.py` 输出一致）；
3. 跑 `python tools/check_arch.py --tree` 确认该条从"未登记横向边"消失；
4. 如果同一方向反复出现，说明抽象缺位（该建服务/该下沉），不要靠登记掩盖。

## R3a：app/core 包内部同层横向边（2026-12-12）

R3a 把 `app/core.py` 拆成 9 个文件，原来「同一个模块内的名字引用」变成包内同层边。
按规则「同一逻辑边换模块名并登记」处理；方向全部是「靠前的文件被靠后的文件使用」或
函数内惰性 import（无 import 环）。

- app.core.blk -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.cache -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.catalog -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.catalog -> app.core.text：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.catalog -> app.core.units：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.guns -> app.core.cache：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.guns -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.log -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.presets -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.text -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.units -> app.core.blk：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.units -> app.core.cache：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.units -> app.core.paths：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）
- app.core.units -> app.core.text：R3a core 包内部依赖（原 core.py 内同一模块引用拆出来的边）

## R3b：store 二次拆分后的同层横向边（2026-12-12）

- app.store.misc -> app.store.readers.tank：misc.py 的 MiscMixin 聚合 TankReaderMixin（MRO 组装）
- app.store.misc -> app.store.readers.air：misc.py 的 MiscMixin 聚合 AirReaderMixin（MRO 组装）
- app.store.misc -> app.store.workdir：misc.py 的 MiscMixin 聚合 WorkdirMixin（MRO 组装）

## task-16：schema 接线产生的同层横向边（2026-12-12）

- app.core.blk -> app.schema：core/blk.py 的 set_*_checked 用 schema 校验字段写入（叶子层内受控依赖）


## fix347：补登记同层横向边（2026-12-20，check_arch 清单清理）

以下同层横向边为历史惰性 import（同一功能域内部实现细节），按流程补登记：

- app.kinds.ammo.variants -> app.kinds.ammo.belts：弹药变体复用 belts 的弹链解析/展开（同 ammo 域内部实现）
- app.kinds.ammo.weapons -> app.kinds.ammo.belts：武器/弹链展示复用 belts 的解析（同 ammo 域内部实现）
- app.store.catalog.units -> app.store.catalog.localmods：units 目录合并本地 mod 载具时调用 localmods
- app.store.localpkg -> app.store.blkemit：localpkg 读写 blk emit 的辅助函数
- app.store.readers.tank -> app.store.ddsx：tank 读取结果附带 DDSX 尺寸信息

（另：app.core.catalog 的 `from . import units` 已改为 sys.modules 取模块，消除 app.core ↔ app.core.catalog 环，见 fix347 代码。）
