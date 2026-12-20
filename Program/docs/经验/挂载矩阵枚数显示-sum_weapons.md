# 挂载矩阵 +1/-1「没用」：枚数显示取错来源（fix350）

## 现象

在挂载矩阵（15 列）格子里的「＋1 / －1」点了以后数量/角标不变，看起来没作用。

## 根因

- 按钮 → `POST /api/save` `kind:'preset_group_set_ammo'` delta ±1 → 改 `wpcost/<unit>/weapons/<编组>/sum_weapons/<ammoKey>` 枚数（**确实生效**）。
- 但矩阵格 `×n` 用的是 `a.blks.length`（该挂点 WeaponPreset 里装了几种武器，通常恒 1）→ 改了 sum_weapons 界面也不变。
- 展开视图 `hpMatrixExpHtml` 同样用 `a.blks.length`。

## 修法（web/js/pages/air-hardpoints.js）

```
function hpSwCount(WP, group, blk){ ... WP[group].sum_weapons ... 按 blk 文件名匹配 key ... }
```
- 匹配：base = blk 文件名去 .blk 小写；先找 key === base 或 endsWith('_'+base)；再退化到去非字母数字 endsWith。
- `hpMatrixHtml(m)`：`const WP=m.weaponPresets||{};`；格内
  `const _swc=hpSwCount(WP, p.name, blk); const n=(_swc!=null)?_swc:((a&&a.blks&&a.blks.length>1)?a.blks.length:1);`
  → `×n`、角标、data-hp-n、hover 卡「数量」都用真实枚数。
- `hpMatrixExpHtml(preset, meta, WP)` 同上；调用 `hpMatrixExpHtml(p,meta,WP)`。
- `reloadAirPayload()` 会重新拉 `/api/ammo`，所以改完立即显示 ×2。

## 实测

- live `/api/ammo/hawk_t1a_early`：`hawk_t1a_sneb` slot2/4 `matra_lr_f4` → 2；cannon → 1；nest_0 slot2/4 → 1。
- live `/api/save` delta +1 → sum_weapons `containers_hawk_t1a_early_nest_0_s2` 1→2；delta -1 → 2→1；之后 `/api/reload` 清掉测试 pending。
- 注意：+1 再 -1 回原值后 pending 不会自动清（既有语义）；没有 wpcost 编组的旧格式行点 +1 会 toast「wpcost 里没有预设编组」。
