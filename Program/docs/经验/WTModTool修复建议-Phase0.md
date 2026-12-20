# WTModTool 修复建议 Phase 0（fix336 · 2026-12-20）：数据正确性 P0/P1

来源：`C:\Users\hutao\Downloads\WTModTool-修复建议.md` §3.1–3.7 / §8 Phase 0 / §9 验收。纯后台实现；未 bump 3.9.7；未动 F: 数据。

## 踩坑与做法
- **3.1 `nest_rack` 首启崩**：`install.boot()` 把 `_mod_weapons=None`；`_nr_snapshot` 用 `hasattr` 判断“有属性”后 `set(None)` → TypeError。要统一走 `store._mod_weapon_set()/_mod_weapon_recipes()`（惰性读 `_custom_weapons.json`）；回滚时 `weaponsSet=None` 写回 `None` 而不是 delattr。回归要**新建 Store.boot() 立即 nest_rack**（不能先调别的把缓存热起来）。
- **3.2 嵌套 container trigger**：`weapon_trigger` 以前只看容器自身 rocket/bomb 块 → 永远 aam。现在沿 `blk` 递归（`loader` 可传实时 `svc.pkg.aces` 树；默认懒打开只读 aces 包），带 `_seen` 环检测 + 深度上限 `_WEAPON_TRIGGER_MAX_HOPS=6`（`layers=5` 有 6 个容器，需 6 跳）。硬编码 `hardpoint_add_ammo` 里"只解一层"的代码已删。
- **3.3 模板/icon**：旧逻辑按 trigger 找第一个预设 → AIM-120D 拿 AIM-9M icon / Spike 拿火箭巢 emitter。模板评分搬到 `wtlib.choose_weapon_template`（`hardpoints.py` 保持 <800 行，arch 不增）：同 blk → (最内层弹药类别, 容器/单体一致, 弹药族, trigger, emitter 合适) 打分。`iconType`：同 blk 模板保留原厂；否则取被挂容器/弹药（container `iconType` 或 rocket/bomb `iconType`）。`hardpoint_set_emitter` 扩展可选 `iconType`（API 入口；UI 按钮下一轮）。
- **3.4 bullets 同步**：新增 `store._set_container_bullets(rel,n,unit)`（+ `EffectsService.set_container_bullets`）：一次写 `bullets`、`amountPerTier`（Int）、wpcost `totalBombCount/totalBombRocketMass`（mass = 最内层弹药 mass×n）、`_default`/同内容孪生（`_twin_weapon_rels` + `_mirror_weapon_edit`）。`rack_set_ammo`（needs 加 effects）和 `weapon_mag`（容器分支）都走它；`rack_set_ammo` 返回 `containerSync`。
- **3.6/3.7 预检**：`GAME_RUNNING_IMAGES=(aces.exe, aces_x64.exe, WarThunderOffline.exe, launcher.exe)` + `_running_game_images()`；`_exclusive_open_probe` 用 CreateFileW(share=0, GENERIC_READ) 测容器占用（不要求写权限）；`_preflight` 与 `restore()` 入口都用；`restore()` 在创建 `_before-restore-*` 之前就拒绝。`paths._GAME_EXE_NAMES` 同步。
- **3.5 `_adopt_untouched`**：仍自动按实际更新清单（兼容），但 `report["adoptUntouched"]` 带差异 {rel, manifest前16, actual前16}、步骤日志 ⚠、`selfCheck.warnings` 里也有；确认/取消交互未做。
- **测试**：`selftest_fix336.py` 用**真实只读 aces/char 内存树**做沙箱；`nest_rack` 会写 `_custom_weapons.json`，测试开头备份、finally 还原；`_adopt_untouched`/`restore`/`_preflight` 用 tempfile + monkeypatch `W.GAME/W.MANIFEST/W._running_game_images/W._exclusive_open_probe/W.verify_backup`，不碰真实清单/备份。
- **基线**：`check_arch` 21 条硬违规、`check_web_surface` 11 项、`selftest_kinds` 静态、`selftest_avionics` 1 项都是 HEAD `22fe829` 旧基线（stash 对照）；本次不增。改 `hardpoints.py` 时注意 800 行预算（放辅助函数进 wtlib 或拆分，别新增未登记同层边）。
