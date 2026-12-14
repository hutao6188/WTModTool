# 存档 profile 安全写入 + 跨国副本 owned/crew 规则

> 2026-12-14（fix266 d5c2303）。现象：①「Local profile request failed」；②跨国副本进游戏报「Vehicle does not belong to this crew country or is not owned」。数据源：`Save/<账号>/profile.sqlite3`（WAL 模式，`profile(id,revision,value)`，`value` 是 JSON）；游戏后端 `backend/service.py`、`backend/mod_loader.py`。

## 一、profile 结构（实测 `admin123订单`）
- `PRAGMA integrity_check=ok`；表 `profile/operations/battles/interrupted_battles/battle_squad_events/pending_battles`；`profile.json` 为 `{"schemaVersion":1,"revision":2350,"profile":{…}}`，revision 与 DB 一致。
- 关键字段：`ownedUnits`（拥有列表，**不是** `vehicles`）、`unlockedUnits`、`modifications{unit:{owned,enabled,research,target,excess,ammunition,initialStockGranted,spaded,needsResearchSelection}}`、`countryCrews{country:{army,aviation,fleet,helicopters:[slot→unit]}}`、`countrySelections`、`crewTraining`。
- 缺失 `initialStockGranted` 等键是**正常**的（大量原版载具也没有），不是损坏。

## 二、「Local profile request failed」根因
- 游戏 UI 的这句是通用兜底：游戏后端任何事务抛异常/`sqlite3.OperationalError`（`service.py` 约 2289 行 `Local profile transaction failed (SQLite code …)`，BUSY/LOCKED）都会显示它。
- 工具的写入链路 `app/store/install/sync.py::_sync_tool_modifications`：
  1. **不检查游戏是否在运行**就写 profile（WAL/锁冲突）；
  2. 循环内 `try/finally: pass` → 异常时 `conn.close()` 不执行 → WAL 锁残留；
  3. `profile.json` 用 `write_text()` 非原子覆盖 8MB；
  4. 会把**游戏 catalog 不认识的 unit** 写进 `modifications`（跨过/已移除副本等孤儿）→ 后端 `DATA[unit]`/`catalog[unit]` KeyError；
  5. 工具从不写 `ownedUnits`/`countryCrews`（跨国 owned 是游戏/存档的）。
- 修法（commit d5c2303）：
  - `_sync_tool_modifications`：`check_game_running()` 为真 → 跳过 profile（只同步 catalog），返回 `gameRunning:true`+提示「先退出游戏」；循环外层 `except BaseException: conn.close(); raise`；`profile.json` 原子写（`_profile_write_json_atomic`：tmp+`os.replace`，不再 `write_text` 8MB）；只写 `_valid_units = unit-catalog ∪ vehicles.json` 里的 unit（其余记 `profileSkippedUnknown`）；sqlite `timeout=5`。
  - 新增 `_profile_apply/_profile_backup`（sqlite online backup + json）/`_profile_ensure_owned`/`_profile_remove_ids`/`_profile_orphan_report`/`_profile_clean_orphans`。
  - 接口：`GET /api/profile-check`（只读孤儿体检）、`POST /api/profile-clean`（先备份到 `Save/<账号>/backups_dsh/<ts>-profile-clean/` 再清孤儿）。清理范围：`ownedUnits/unlockedUnits/modifications/countryCrews/crewGroups/countrySelections/crewTraining`；孤儿= `mod_` 开头且不在 `unit-catalog ∪ vehicles.json`。
  - 实测（临时复制 profile）：orphans=31 → clean removed=31、backup=true、revision+1、profile.json 同步；二次 ensure 幂等；再体检 orphans=[]。

## 三、跨国副本「不属于该乘员国 / 未拥有」
- 游戏判定 `backend/service.py` 约 1201-1207：
  ```
  definition = self._unit(unit)            # unit 必须在 self.catalog
  if (not self._is_owned(profile,unit) or definition['country'] != country
      or unit_group is None or group not in CREW_GROUPS):
      raise ValueError('Vehicle does not belong to this crew country or is not owned')
  ```
  `_is_owned` = `unit in profile['ownedUnits']` 且 `masterUnit` 也在。
- catalog 来源：`data/unit-catalog.json` + 启动时 `mod_loader.install(project, catalog_document['units'])`（由 `Mod/wt_cross_nation/vehicles.json` 生成并**动态加入** catalog）。
- **关键坑**：`backend/mod_loader.py:552`：
  ```
  if base not in catalog or name in catalog: raise ValueError("生成的模组载具注册表无效")
  ```
  → **新 schema 的跨国/自定义副本 id 绝不能提前写进 `data/unit-catalog.json`**，否则 `mod_loader.install` 整包加载失败（游戏后端起不来）。只有 0.9.5 旧 schema（无 mod_loader）才写 `_write_catalog_copy` 别名；`cross_nation_fix_tree` 的 `_write_catalog_copy` 已按 `_cross_mod_probe().schema` 门控。
- 跨国副本正确状态三处一致：**vehicles.json 有该 id + `country=country_<目标国>`**（新 schema 的 `country` 由 mod_loader 写进 definition）、**`profile.ownedUnits` 含该 id**（且 `masterUnit` 若存在也要有）。
- 实测本机现场：`vehicles.json` 只有 `..._germany` 一条；`..._usa` 在 `profile.ownedUnits` 里但不在 vehicles.json/unit-catalog → 游戏报 not owned/Unknown；`_usa` 是跨国删除后未清 profile 留下的孤儿。
- 修法（commit d5c2303）：
  - `_cross_mod_save`：写完 vehicles.json 后 `_profile_ensure_owned(当前副本 ids)`（只对 `unit-catalog ∪ vehicles.json` 已知 id；游戏运行中跳过并 note）；新 schema 不写 unit-catalog，旧 schema 才写 catalog 别名。
  - `_cross_mod_remove` / `cross_nation_remove`：移除后 `_profile_remove_ids([id])`（先备份）清 owned/unlocked/modifications/crew/crewTraining/selection。
  - `cross_nation_fix_tree`：ledger（`data/_cross_nation.json`）有而 vehicles.json 缺的副本先补 entry 再 `_cross_mod_save`（`_usa` 可恢复）+ 保证 owned。
  - 用户恢复顺序：先重跑「修复科技树/重建 vehicles.json」让缺的副本回来（或删掉孤儿），再清 profile 孤儿/重进游戏。

## 四、验证
- `GET /api/profile-check`（只读）→ `orphans/refs`；`POST /api/profile-clean` → `{removed,backup,revision}`；`/api/ammo` 等接口受 `ContainerAclError` 影响另见 `ACL权限与错误提示.md`。
- 相关文件：`app/store/install/sync.py`（profile 方法）、`app/store/effects/crossmods.py`（`_cross_mod_save`）、`crossmods2.py`（`_cross_mod_remove`）、`app/kinds/crossnation.py`（`cross_nation_fix_tree`/`cross_nation_remove`）、`app/webapi/handlers_get.py`/`handlers_post.py`/`routes.py`（profile-check/profile-clean）、`app/store/install/install.py`（boot 重置相关缓存）。
