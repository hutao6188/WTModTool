# 东京地图 terrain.jpg 尺寸限制与堆损坏回退（fix310，2026-12-18）

> 对象：F: `client/content/pkg_local/levels/tokyo_240_terrain.jpg` / `tokyo_metro_terrain.jpg` + `client/WarThunderCDK/levels/` 同名副本。
> 相关：`work/nuclear-tokyo-data-inventory.md`、`JapanWorld/STATUS.md`。

## 1. 现象
- 12-18 02:30 / 02:37 把底图换成 16384²（122.9MB，`tokyo_metro`）与 32768²（229.8MB，`tokyo_240`）后，
  游戏两次（02:43、02:48）在 `loading map introduction level=levels/tokyo_240_terrain.bin` 后退出码 **-1073740940（0xC0000374 HEAP_CORRUPTION）**，无 FATAL。
- 12-17 12:12 能正常进游戏的日志：`levels/tokyo_240_terrain.jpg` 为 **2048×2048 / 16.00 MiB** 纹理（`work/logs/2026_12_17_12_12_31__86704.log`）。

## 2. 修法（已做）
- 4 处全部恢复为安全备份（2048×2048）：
  - `tokyo_240_terrain.jpg` ← `JapanWorld/build/tokyo_240/backups/tokyo_240_terrain.jpg.before_gsi_map`（0.69MB，sha256 `d213d2655754…`）
  - `tokyo_metro_terrain.jpg` ← `JapanWorld/build/tokyo_metro/backups/tokyo_metro_terrain.jpg.before_gsi16384`（0.8MB，sha256 `2d1648547adb…`）
- 被换下的超大文件备份到 `work/_backup_fix310-20261218-031643/levels_oversized/`（未删）；三个 `before_*` 备份保留。
- 该事故与 WTModTool 工具/Mod 数据无关（纯地图工作流改图导致）。

## 3. 限制（写进流程）
- **`levels/*_terrain.jpg` 单张 ≤ 2048×2048（或实机验证安全的尺寸）**；16384/32768 单张会堆损坏。
- 高分辨率底图只能走**分块 / 图集**（并实机验证）；`gsi_layered` 32768 单张、`gsi_ort` 16384/21504 只能当素材，不要直接覆盖 `*_terrain.jpg`。
- 恢复后需重启游戏验证 `loading map introduction`（本次恢复 ~ 12-17 12:12 OK 状态；实机确认由用户启动完成）。
- 参考：`work/_backup_fix310-20261218-031643/fix310_report.json`（前后 hash/尺寸）。
