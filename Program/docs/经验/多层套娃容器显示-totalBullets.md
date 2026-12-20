# 多层套娃容器显示 + EF2000 太空飞鼠弹巢套娃 AIM-120D

## 用户需求

德国 EF2000 (ef_2000_block_10) 原来用「8 联装攻击 (9M120 Ataka)」套娃 AIM-120D。
现在要换成 太空飞鼠弹巢（Mighty Mouse，AERO-7A 火箭巢 19 管），里面换 AIM-120D；并做 1/2/3 层。

## 已做（数据，装在 F:）

- `preset_ffar_120d`     layers=0 (1层)  19 / 挂点   → 12 挂点 = 228
- `preset_ffar_120d_2`   layers=1 (2层)  361 / 挂点  → 4332
- `preset_ffar_120d_3`   layers=2 (3层)  6859 / 挂点 → 82308
- slots: 1,2,3,4,5,6,8,9,10,11,12,13（和 preset_15 一样）
- rackBlk = gamedata/weapons/containers/aero_7a_2_75_in_ffar_mighty_mouse.blk
- ammoBlk = gamedata/weapons/rocketguns/us_aim_120d.blk
- 旧 preset_15 / preset_kh38 未动。

## fix352：显示修正（app/store/links/mounts.py `_hardpoint_item`）

1. `target` 深层解析：若 `target.category == "container"` 则继续 `container_target` 追（≤8 层，`_seen` 防环）→ category/icon/rocket/bomb/hover 卡正确（之前是 container，参数空）。
2. `totalBullets`：容器链 bullets 连乘（19 → 361 → 6859）。
3. `cnName` 的 `×N` 用 `total_bullets or n_bullets`。
4. JS `hpAmmoCount` 优先 `it.totalBullets`。

## 测试

`selftest_fix352.py`: 动态断言 `preset_ffar_120d_s1` totalBullets=19、`preset_ffar_120d_2_s1`=361 (cnName 含 ×361, category missile_aam)、`preset_ffar_120d_3_s1`=6859; 静态断言源码。
