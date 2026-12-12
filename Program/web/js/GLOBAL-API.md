# 全局 API 面（GLOBAL-API）

> 自动生成：`python tools/check_web_surface.py --generate`（不要手改本文件，改完代码重新生成）。
> 机器可读版：`web/js/global-api.json`。校验：`python tools/check_web_surface.py`。

层级与加载顺序（**铁律**）：

```
/js/legacy/01-boot-version-errbar.js
/js/legacy/02-i18n-switcher.js
/js/legacy/03-app-main.js
/js/shared-classic/armor-utils.js
/js/shared-classic/ammo-utils.js
/js/pages/ammo.js
/js/pages/armor.js
/js/pages/air.js
/js/pages/mesh.js
/js/pages/ship.js
/js/pages/power.js
/js/pages/smoke.js
/js/pages/electronics.js
/js/pages/weight.js
/js/pages/overview.js
/js/legacy/04-glossary-watermark.js
/js/legacy/05-syncbar-longapi.js
```

## 文件与对外暴露

| 文件 | 类别 | 行数 | 对外暴露（顶层函数/变量） |
|---|---|---:|---|
| `/js/legacy/01-boot-version-errbar.js` | legacy | 21 | — |
| `/js/legacy/02-i18n-switcher.js` | legacy | 8 | — |
| `/js/legacy/03-app-main.js` | legacy | 7018 | `$`、`AE_RULES`、`AE_TIP`、`AIR_AERO_MODE`、`AIR_ARMOR_NOTE`、`AIR_LABEL`、`AIR_SIMPLE_PRESETS`、`ALERT_ARMOR`、`AMMO_CAT`、`AMMO_PAGE`、`AMMO_PICK_CATS`、`AMMO_SHOW_SHARED`、`AMMO_SUFFIX_CN`、`API_DEBUG_ON`、`API_TIMEOUT_MS`、`ARMOR_MATERIALS`、`ARMOR_TIPS`、`BATCH_ERA`、`BOMB_FILTER`、`BOMB_FLAG_CN`、`BR_BYM_LABEL`、`BUCKET_CN`、`BULLET_TYPES`、`CHANGELOG_PAGES`、`CHANGE_ID_KEYS`、`CL_DETAIL_RETURN`、`CL_PAGE`、`CMP`、`CMP_BIG_KEY`、`CMP_BRANCH_CN`、`CMP_CHARTS`、`CMP_COLORS`、`CMP_COUNTRIES`、`CMP_COUNTRY_FULL`、`CMP_DIFF_ON`、`CMP_DIST_CAP`、`CMP_KIND_CN`、`CMP_KLINE`、`CMP_LIB`、`CMP_LIB_ERR`、`CMP_LIB_REASON`、`CMP_LIB_STALE`、`CMP_LINEDIFFS`、`CMP_MAX`、`CMP_PICK_N`、`CMP_POOL`、`CMP_SLOPE`、`CMP_TREE_PICK`、`CMP_YAW0`、`CM_CAL_FACTOR`、`CM_TIPS`、`COUNTRY_ABBR`、`COUNTRY_CN`、`CROSS_UNITS`、`DART_C`、`DART_LIMITS_DEF`、`DART_MATERIALS`、`EXPLOSIVES`、`FILTER`、`FLAG_LIST`、`FLAG_MAIN_CODES`、`GUIDANCE_CONVERT_TYPES`、`GUIDANCE_TYPE_CN`、`HAS_PART3D`、`HAS_TURRET_GROUP`、`HP_FACTOR`、`HP_INFO`、`HP_META`、`HP_VIEWS`、`INTEGRITY_BROKEN`、`KIND2TYPE`、`KIND_CN`、`KIND_NOTE`、`KIND_ORDER`、`KIND_SHORT`、`KIND_TABS`、`LAYER_CN`、`LAYER_LEGEND`、`LAYOUTS`、`LAYOUTS_LOADING`、`LINK_PANEL_REFRESH`、`MODS_PENDING`、`MOD_ONLY`、`NLB_ON`、`NOISE_PREFIXES`、`OPT`、`PAY_TIP`、`PENDING`、`PENDING_OP_CN`、`RACK_LIB`、`RADAR_MODE`、`RADAR_SIMPLE_PRESETS`、`ROCKET_FLDS`、`ROMAN`、`SEEKER_FLDS`、`SHOW_PLACEHOLDER`、`TAB_GROUPS`、`TAB_GROUP_OF`、`TREE_COL`、`TREE_FLAG`、`TREE_FLAG_KEY`、`UNITS`、`UNIT_CACHE`、`V3`、`V3KEY`、`V3OPT`、`V3SEL`、`V3SHOWN`、`VIEW`、`WANTPART`、`WARM_LABELS`、`WN`、`W_KEY_PREFIXES`、`_UMAP`、`_ammoMore`、`_ammoScroll`、`_apiRaw`、`_dirtySyncTimer`、`_flushInFlight`、`_loadState`、`_openSeq`、`_pollBusy`、`_saveState`、`addCmpSel`、`afterSave`、`ammoEffect`、`api`、`appliedChanges`、`applyTheme`、`applyTreeFlagBg`、`applyViewUI`、`beltNameCn`、`bindAmmoCompare`、`bindAmmoCompareSteps`、`bindCmp3dHover`、`bindCmpChartHover`、`bindCmpKlineDiffHover`、`bindCmpKlineHover`、`bindCmpLineDiffHover`、`bindCrossStrip`、`bindLoadoutLimit`、`bindRadarFieldsPanel`、`bindTreeClicks`、`bindVehicleControls`、`buildFilters`、`bulkEditDialog`、`bumpDirtyNow`、`changeFieldCount`、`clDetailClose`、`clDetailOpen`、`clDetailOpen_`、`clGoPage`、`clI18nArr`、`clI18nText`、`clLang`、`clPageBody`、`clPageDetail`、`clearSaveError`、`closeCmpBig`、`closeDlg`、`cmCalShow`、`cmCalStore`、`cmp3dAttrs`、`cmp3dGeom`、`cmpAngChart`、`cmpAngleBar`、`cmpBackToVehicleTree`、`cmpBest`、`cmpBigRotate`、`cmpCandList`、`cmpChartCard`、`cmpCoefAt`、`cmpCountryCardHtml`、`cmpCountryCounts`、`cmpCountryOfBelt`、`cmpCountrySectionHtml`、`cmpCountryUnits`、`cmpDistBar`、`cmpDistChart`、`cmpDistMax`、`cmpFirstNum`、`cmpFocusTreeUnit`、`cmpGroupHasUnit`、`cmpHeatColor`、`cmpHeatText`、`cmpHeatmap`、`cmpHitpoints`、`cmpIcon`、`cmpKlineBody`、`cmpKlineDiffHtml`、`cmpKlineSection`、`cmpLegendHtml`、`cmpLineDiffHtml`、`cmpLineSvg`、`cmpLoadUnitAmmoFilter`、`cmpMaxDistOf`、`cmpN`、`cmpNiceMax`、`cmpNormSection`、`cmpNormalize`、`cmpNum`、`cmpNumRow`、`cmpOpenAmmoLibrary`、`cmpPen`、`cmpPenAt`、`cmpPickVehicles`、`cmpPrepareTreePick`、`cmpRAF`、`cmpRowHtml`、`cmpSelectCountry`、`cmpSeriesColor`、`cmpSlopeGroups`、`cmpSlopeM`、`cmpSlopeModel`、`cmpSlopePreset`、`cmpSurfCtx`、`cmpSurfSection`、`cmpSurface3d`、`cmpSurface3dOverlay`、`cmpSurfaceBars`、`cmpTakeTreeUnit`、`cmpTextRow`、`cmpTraj`、`cmpTrajChart`、`cmpTreeBar`、`cmpVehicleList`、`cnLabel`、`collectChanges`、`crossCountryName`、`crossKindName`、`crossKindOf`、`crossMetaLine`、`crossNationDialog`、`crossRemoveUnit`、`crossUnitImg`、`crossUnitMatches`、`crossUnitsStripHtml`、`curKind`、`currentKind`、`delCmpSel`、`dirtyCount`、`dirtyDebounce`、`dirtySeeded`、`duplicateDialog`、`effParts`、`effPreviewHtml`、`enhanceNumInputs`、`ensureCmpPool`、`ensureCmpSlope`、`enterCmpAmmoStep`、`esc`、`explosiveStrength`、`flagCodeOfCountry`、`flagGridHtml`、`flushPendingEdits`、`foldHints`、`groupTabs`、`hpShow`、`hpStore`、`installDisabledReason`、`isPlaceholderUnit`、`isTtCollapsed`、`layoutCountry`、`layoutFor`、`loadCrossUnits`、`loadExplosives`、`loadFieldOptions`、`loadFlagList`、`loadLayouts`、`loadMaterials`、`loadUnits`、`loadWeaponNames`、`loadoutLimitHtml`、`matSelect`、`mode`、`nlbState`、`num`、`numDecimals`、`openAmmoCompare`、`openCmpBig`、`openCrossManage`、`openGroupPopup`、`openPendingPanel`、`openSettingsDialog`、`openUnit`、`optSelect`、`pendingGroups`、`pendingRowHtml`、`phVisible`、`pickCmpVehicle`、`placeholderCount`、`poll`、`pollBody`、`pollTimer`、`post`、`prettyStem`、`rankLabel`、`recalcSeg`、`refetchData`、`refreshAfterPendingChange`、`refreshModsPending`、`refreshOrigAfterSave`、`refreshRadarFieldsPanel`、`renderAmmoCompare`、`renderChangelog`、`renderCmpAmmoPicker`、`renderCmpBody`、`renderCmpCands`、`renderCmpCountries`、`renderCmpPickPage`、`renderCmpSel`、`renderCmpVList`、`renderCmpVehicles`、`renderPendingPanel`、`renderTab`、`renderTabGroups`、`renderTabs`、`renderUnitList`、`renderUnits`、`restoreVehicle`、`revertPendingAll`、`revertPendingOne`、`saveTreeFlag`、`scheduleCmpBody`、`scheduleDirtySync`、`setHtml`、`setMode`、`setText`、`setTtCollapsed`、`setUnitView`、`setView`、`shotFreqShort`、`showChangelog`、`showDetail`、`showNotReadyBanner`、`showSaveError`、`showTree`、`so`、`syncCmpDistUI`、`syncDirtyFromServer`、`syncRail`、`tabGroup`、`tabGroupOf`、`tabsOfKind`、`techTreeCountryPicker`、`techTreeHtml`、`tipKey`、`toast`、`toastUnitChange`、`trText`、`treeFlagCode`、`ttColKey`、`unitById`、`unitIndex`、`unitListHtml`、`unitTag`、`updateCmpAngle`、`updateCrumbs`、`updateDirtyBadge`、`viewErrorLog`、`warnMountWeight`、`wname` |
| `/js/legacy/04-glossary-watermark.js` | legacy | 140 | `GLOSSARY_TIPS`、`applyGlossaryTips` |
| `/js/legacy/05-syncbar-longapi.js` | legacy | 84 | — |
| `/js/main.js` | shim | 49 | `VERSION`、`boot`、`shared` |
| `/js/pages/air.js` | page | 2318 | `_aeRead`、`_hpChip`、`_hpDelBtn`、`airAeroDialectHtml`、`airAeroHtml`、`airAeroRow`、`airAutoTune`、`airAutoTw`、`airCn`、`airEngineAdvCollect`、`airEngineAdvHints`、`airEngineAdvHtml`、`airEngineHtml`、`airFuelHtml`、`airGroupsHtml`、`airHeadHtml`、`airPerfHtml`、`airSimpleHtml`、`airSkinPartsHtml`、`applyAirEngineAdv`、`bindAirEngineAdv`、`bindAirPerf`、`bindAirSimple`、`bindHardpoints`、`cmKindOf`、`countermeasureHtml`、`countermeasuresHtml`、`eraArmorDecorDialog`、`hardpointRow`、`hardpointsHtml`、`hpApplyView`、`hpBindView`、`hpBuildInfo`、`hpItemCardHtml`、`hpItemIcon`、`hpItemName`、`hpMatrixExpHtml`、`hpMatrixHtml`、`hpSmooth`、`hpTierMeta`、`loadAirThen`、`matEqText`、`modAmmoDialog`、`nestRackDialog`、`newHardpointAmmoDialog`、`newRackDialog`、`payRow`、`payloadHtml`、`presetAddAmmoDialog`、`rackDragEditorHtml`、`rackEditDialog`、`rackSetAmmoDialog`、`reloadAirPayload`、`renderAirAero`、`renderAirArmor`、`renderAirPayload`、`renderAirPower`、`renderHardpointMap`、`replaceAmmoDialog`、`skinMatHtml` |
| `/js/pages/ammo.js` | page | 2037 | `_ammoMoreClick`、`addAmmoDialog`、`addVariantDialog`、`ammoBeltShared`、`ammoBeltStats`、`ammoBeltUsable`、`ammoGridHtml`、`ammoGunHasModTree`、`ammoItemBody`、`ammoItemHtml`、`ammoUnlockToggle`、`ammoVariantHtml`、`ammoWeaponCards`、`beltHtml`、`bindAmmoCatalog`、`bindDarts`、`bombFlagTags`、`bulletEditorHtml`、`collectDarts`、`customWeaponDialog`、`cwDel`、`dartBlockHtml`、`dartLimits`、`dartMaterialCn`、`explosivesDialog`、`findAmmoItem`、`flushAmmoEdits`、`guidanceNeedTags`、`loPenetration`、`mountVariantDialog`、`newBeltDialog`、`newBulletDialog`、`normalizeAmmoCatalog`、`openAmmoDistributeDialog`、`openAmmoEditor`、`propulsionHtml`、`reloadAmmoCatalog`、`renderAmmo`、`renderAmmoCatalog`、`seekerDetailHtml`、`seekerFieldsHtml`、`stowageCardHtml`、`torpedoReadonlyHtml` |
| `/js/pages/armor.js` | page | 382 | `armorGroupRow`、`armorPartRow`、`batchDialog`、`cnPart`、`isNoisePart`、`partWeight`、`pushKinds`、`renderArmor`、`treeHtml` |
| `/js/pages/electronics.js` | page | 736 | `apsHtml`、`avionicsHtml`、`bindRadarSimple`、`devicesHtml`、`electronicsHtml`、`radarFieldsPanelHtml`、`radarSimpleHtml`、`refreshElectronicsRow`、`renderElectronics`、`restoreSensors` |
| `/js/pages/mesh.js` | page | 636 | `bindV3PanelInputs`、`bindV3Shell`、`layerTag`、`qColor`、`renderMesh`、`syncV3Chips`、`v3Legend`、`v3List`、`v3Panel`、`v3PushFilters`、`v3Select`、`v3Shell`、`wait3D` |
| `/js/pages/overview.js` | page | 80 | `renderOverview` |
| `/js/pages/power.js` | page | 135 | `overheatDialog`、`powerFieldsHtml`、`renderPower`、`zoOpt` |
| `/js/pages/ship.js` | page | 242 | `bindShipInputs`、`oldShipArmorHtml`、`oldShipWeaponsHtml`、`renderShipArmor`、`renderShipWeapons`、`shipCn`、`shipGroupRow`、`shipGuard`、`shipPartRow`、`shipShellRowHtml`、`shipWeaponsHtml` |
| `/js/pages/smoke.js` | page | 71 | `renderSmoke` |
| `/js/pages/weight.js` | page | 73 | `brBaseTitle`、`brHtml`、`renderBR` |
| `/js/shared/api.js` | shim | 42 | `legacyApi` |
| `/js/shared/dirty.js` | shim | 35 | — |
| `/js/shared/dom.js` | shim | 54 | — |
| `/js/shared/i18n.js` | shim | 40 | — |
| `/js/shared/state.js` | shim | 44 | — |
| `/js/shared-classic/ammo-utils.js` | shared-classic | 236 | `ammoPickCat`、`bindAmmo`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo` |
| `/js/shared-classic/armor-utils.js` | shared-classic | 84 | `armorEff`、`bindAirInputs`、`cssq`、`kindOfArmorPart`、`kindOfSub`、`kindsFromLayersBuckets`、`part3dTag`、`sortParts` |

## 符号明细（谁定义 / 谁调用 / 何时可删）

| 符号 | 定义处 | 类别 | 被谁调用 | 何时可删 |
|---|---|---|---|---|
| `$` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/legacy/05-syncbar-longapi.js`、`/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared-classic/armor-utils.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AE_RULES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AE_TIP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_AERO_MODE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_ARMOR_NOTE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_LABEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_SIMPLE_PRESETS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ALERT_ARMOR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_CAT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_PAGE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_PICK_CATS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_SHOW_SHARED` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_SUFFIX_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `API_DEBUG_ON` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `API_TIMEOUT_MS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ARMOR_MATERIALS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ARMOR_TIPS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js`、`/js/pages/ship.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BATCH_ERA` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BOMB_FILTER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BOMB_FLAG_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BR_BYM_LABEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/weight.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BUCKET_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BULLET_TYPES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CHANGELOG_PAGES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CHANGE_ID_KEYS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CL_DETAIL_RETURN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CL_PAGE` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_BIG_KEY` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_BRANCH_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_CHARTS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COLORS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COUNTRIES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COUNTRY_FULL` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_DIFF_ON` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_DIST_CAP` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_KIND_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_KLINE` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_ERR` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_REASON` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_STALE` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LINEDIFFS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_MAX` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_PICK_N` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_POOL` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_SLOPE` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_TREE_PICK` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_YAW0` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CM_CAL_FACTOR` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CM_TIPS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `COUNTRY_ABBR` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `COUNTRY_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CROSS_UNITS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_C` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_LIMITS_DEF` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_MATERIALS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `EXPLOSIVES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FILTER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FLAG_LIST` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FLAG_MAIN_CODES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GLOSSARY_TIPS` | `/js/legacy/04-glossary-watermark.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GUIDANCE_CONVERT_TYPES` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GUIDANCE_TYPE_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HAS_PART3D` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HAS_TURRET_GROUP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/shared-classic/armor-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_FACTOR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_INFO` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_META` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_VIEWS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `INTEGRITY_BROKEN` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND2TYPE` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_NOTE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_ORDER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_SHORT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_TABS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYER_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYER_LEGEND` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYOUTS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYOUTS_LOADING` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LINK_PANEL_REFRESH` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `MODS_PENDING` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `MOD_ONLY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `NLB_ON` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `NOISE_PREFIXES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `OPT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/ship.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PAY_TIP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PENDING` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PENDING_OP_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RACK_LIB` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RADAR_MODE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RADAR_SIMPLE_PRESETS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ROCKET_FLDS` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ROMAN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `SEEKER_FLDS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `SHOW_PLACEHOLDER` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TAB_GROUPS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TAB_GROUP_OF` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_COL` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_FLAG` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_FLAG_KEY` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `UNITS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `UNIT_CACHE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3KEY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3OPT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js`、`/js/shared-classic/armor-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3SEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3SHOWN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `VERSION` | `/js/main.js` | shim | — | 旧调用点全部改用 window.__WTSHARED 之后 |
| `VIEW` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WANTPART` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WARM_LABELS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `W_KEY_PREFIXES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_UMAP` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_aeRead` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `_ammoMore` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_ammoMoreClick` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `_ammoScroll` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_apiRaw` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_dirtySyncTimer` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_flushInFlight` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_hpChip` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `_hpDelBtn` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `_loadState` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_openSeq` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_pollBusy` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_saveState` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `addAmmoDialog` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `addCmpSel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `addVariantDialog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `afterSave` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `airAeroDialectHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airAeroHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airAeroRow` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airAutoTune` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airAutoTw` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airCn` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airEngineAdvCollect` | `/js/pages/air.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airEngineAdvHints` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airEngineAdvHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airEngineHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airFuelHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airGroupsHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airHeadHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airPerfHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airSimpleHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `airSkinPartsHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoBeltShared` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoBeltStats` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoBeltUsable` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoEffect` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ammoGridHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoGunHasModTree` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoItemBody` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoItemHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoPickCat` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `ammoUnlockToggle` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoVariantHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ammoWeaponCards` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `api` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/api.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `appliedChanges` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyAirEngineAdv` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `applyGlossaryTips` | `/js/legacy/04-glossary-watermark.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyTheme` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyTreeFlagBg` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyViewUI` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `apsHtml` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `armorEff` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js`、`/js/pages/mesh.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `armorGroupRow` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `armorPartRow` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `avionicsHtml` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `batchDialog` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `beltHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `beltNameCn` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/pages/overview.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindAirEngineAdv` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindAirInputs` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bindAirPerf` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindAirSimple` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindAmmo` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bindAmmoCatalog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindAmmoCompare` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindAmmoCompareSteps` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmp3dHover` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmpChartHover` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmpKlineDiffHover` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmpKlineHover` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmpLineDiffHover` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCrossStrip` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindDarts` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindHardpoints` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindLoadoutLimit` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindRadarFieldsPanel` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindRadarSimple` | `/js/pages/electronics.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindShipInputs` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindTreeClicks` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindV3PanelInputs` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindV3Shell` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bindVehicleControls` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bombEditorHtml` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bombFlagTags` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `boot` | `/js/main.js` | shim | — | 旧调用点全部改用 window.__WTSHARED 之后 |
| `brBaseTitle` | `/js/pages/weight.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `brHtml` | `/js/pages/weight.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `buildFilters` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bulkEditDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bulletEditorHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `bumpDirtyNow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `changeFieldCount` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clDetailClose` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clDetailOpen` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clDetailOpen_` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clGoPage` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clI18nArr` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clI18nText` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clLang` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clPageBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clPageDetail` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clearSaveError` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `closeCmpBig` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `closeDlg` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/power.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmCalShow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmCalStore` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmKindOf` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `cmp3dAttrs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmp3dGeom` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpAngChart` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpAngleBar` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpBackToVehicleTree` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpBest` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpBigRotate` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCandList` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpChartCard` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCoefAt` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCountryCardHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCountryCounts` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCountryOfBelt` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCountrySectionHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpCountryUnits` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpDistBar` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpDistChart` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpDistMax` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpFirstNum` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpFocusTreeUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpGroupHasUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpHeatColor` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpHeatText` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpHeatmap` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpHitpoints` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpIcon` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpKlineBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpKlineDiffHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpKlineSection` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpLegendHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpLineDiffHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpLineSvg` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpLoadUnitAmmoFilter` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpMaxDistOf` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpNiceMax` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpNormSection` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpNormalize` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpNum` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpNumRow` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpOpenAmmoLibrary` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpPen` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpPenAt` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpPickVehicles` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpPrepareTreePick` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpRAF` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpRowHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSelectCountry` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSeriesColor` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSlopeGroups` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSlopeM` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSlopeModel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSlopePreset` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSurfCtx` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSurfSection` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSurface3d` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSurface3dOverlay` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSurfaceBars` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTakeTreeUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTextRow` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTraj` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTrajChart` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTreeBar` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpVehicleList` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cnLabel` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cnPart` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `collectChanges` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `collectDarts` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `countermeasureHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `countermeasuresHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `crossCountryName` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossKindName` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossKindOf` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossMetaLine` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossNationDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossRemoveUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossUnitImg` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossUnitMatches` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `crossUnitsStripHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cssq` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/legacy/03-app-main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/shared-classic/ammo-utils.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `curKind` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `currentKind` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `customWeaponDialog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `cwDel` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `dartBlockHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `dartLimits` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `dartMaterialCn` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `delCmpSel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `devicesHtml` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `dirtyCount` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/shared/dirty.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `dirtyDebounce` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `dirtySeeded` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `duplicateDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `effParts` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `effPreviewHtml` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `electronicsHtml` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `enhanceNumInputs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ensureCmpPool` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ensureCmpSlope` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `enterCmpAmmoStep` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `eraArmorDecorDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `esc` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared-classic/armor-utils.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `explosiveStrength` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `explosivesDialog` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `findAmmoItem` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `flagCodeOfCountry` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `flagGridHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `flushAmmoEdits` | `/js/pages/ammo.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `flushPendingEdits` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/ship.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `foldHints` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `groupTabs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `guidanceNeedTags` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hardpointRow` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hardpointsHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpApplyView` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpBindView` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpBuildInfo` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpItemCardHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpItemIcon` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpItemName` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpMatrixExpHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpMatrixHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpShow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `hpSmooth` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `hpStore` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `hpTierMeta` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `installDisabledReason` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `isNoisePart` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `isPlaceholderUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `isTtCollapsed` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `kindOfArmorPart` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `kindOfSub` | `/js/shared-classic/armor-utils.js` | shared-classic | — | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `kindsFromLayersBuckets` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/mesh.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `layerTag` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `layoutCountry` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `layoutFor` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `legacyApi` | `/js/shared/api.js` | shim | — | 旧调用点全部改用 window.__WTSHARED 之后 |
| `loPenetration` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `loadAirThen` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `loadCrossUnits` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadExplosives` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadFieldOptions` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadFlagList` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadLayouts` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadMaterials` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadUnits` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadWeaponNames` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadoutLimitHtml` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `matEqText` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `matSelect` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `missileEditorHtml` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `modAmmoDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `mode` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/weight.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `mountVariantDialog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `nestRackDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `newBeltDialog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `newBulletDialog` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `newHardpointAmmoDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `newRackDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `nlbState` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `normalizeAmmoCatalog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `num` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `numDecimals` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `oldShipArmorHtml` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `oldShipWeaponsHtml` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `openAmmoCompare` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openAmmoDistributeDialog` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `openAmmoEditor` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `openCmpBig` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openCrossManage` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openGroupPopup` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openPendingPanel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openSettingsDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `optSelect` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `overheatDialog` | `/js/pages/power.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `part3dTag` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `partWeight` | `/js/pages/armor.js` | page | `/js/shared-classic/armor-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `payRow` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `payloadHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `pendingGroups` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pendingRowHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `phVisible` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pickCmpVehicle` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `placeholderCount` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `poll` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pollBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pollTimer` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `post` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/api.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `powerFieldsHtml` | `/js/pages/power.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `presetAddAmmoDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `prettyStem` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `propulsionHtml` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `pushKinds` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `qColor` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `rackDragEditorHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `rackEditDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `rackSetAmmoDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `radarFieldsPanelHtml` | `/js/pages/electronics.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `radarSimpleHtml` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `rankLabel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `recalcSeg` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refetchData` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshAfterPendingChange` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshElectronicsRow` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `refreshModsPending` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshOrigAfterSave` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshRadarFieldsPanel` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `reloadAirPayload` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `reloadAmmo` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/legacy/03-app-main.js`、`/js/pages/air.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `reloadAmmoCatalog` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAirAero` | `/js/pages/air.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAirArmor` | `/js/pages/air.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAirPayload` | `/js/pages/air.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAirPower` | `/js/pages/air.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAmmo` | `/js/pages/ammo.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAmmoCatalog` | `/js/pages/ammo.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderAmmoCompare` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderArmor` | `/js/pages/armor.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderBR` | `/js/pages/weight.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderChangelog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpAmmoPicker` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpCands` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpCountries` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpPickPage` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpSel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpVList` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderCmpVehicles` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderElectronics` | `/js/pages/electronics.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderHardpointMap` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderMesh` | `/js/pages/mesh.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderOverview` | `/js/pages/overview.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderPendingPanel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderPower` | `/js/pages/power.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderShipArmor` | `/js/pages/ship.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderShipWeapons` | `/js/pages/ship.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderSmoke` | `/js/pages/smoke.js` | page | `/js/legacy/03-app-main.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `renderTab` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderTabGroups` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderTabs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderUnitList` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderUnits` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `replaceAmmoDialog` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `restoreSensors` | `/js/pages/electronics.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `restoreVehicle` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `revertPendingAll` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `revertPendingOne` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `saveTreeFlag` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `scheduleCmpBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `scheduleDirtySync` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `seekerDetailHtml` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `seekerFieldsHtml` | `/js/pages/ammo.js` | page | `/js/shared-classic/ammo-utils.js` | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `setHtml` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setMode` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setText` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setTtCollapsed` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setUnitView` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setView` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `shared` | `/js/main.js` | shim | `/js/pages/ammo.js` | 旧调用点全部改用 window.__WTSHARED 之后 |
| `shipCn` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shipGroupRow` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shipGuard` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shipPartRow` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shipShellRowHtml` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shipWeaponsHtml` | `/js/pages/ship.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `shotFreqShort` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/pages/ship.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showChangelog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showDetail` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showNotReadyBanner` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showSaveError` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showTree` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `skinMatHtml` | `/js/pages/air.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `so` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `sortParts` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js`、`/js/pages/ship.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `stowageCardHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `syncCmpDistUI` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncDirtyFromServer` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncRail` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncV3Chips` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `tabGroup` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `tabGroupOf` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `tabsOfKind` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `techTreeCountryPicker` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `techTreeHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `tipKey` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `toast` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/main.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `toastUnitChange` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `torpedoReadonlyHtml` | `/js/pages/ammo.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `trText` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `treeFlagCode` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `treeHtml` | `/js/pages/armor.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `ttColKey` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `unitById` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `unitIndex` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `unitListHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `unitTag` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateCmpAngle` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateCrumbs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateDirtyBadge` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `v3Legend` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `v3List` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `v3Panel` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `v3PushFilters` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `v3Select` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `v3Shell` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `viewErrorLog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `wait3D` | `/js/pages/mesh.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |
| `warnMountWeight` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `wname` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js`、`/js/pages/overview.js`、`/js/pages/ship.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `zoOpt` | `/js/pages/power.js` | page | — | 该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后 |

## 跨文件引用（已登记的「接口面」）

- `/js/legacy/03-app-main.js` → `/js/legacy/04-glossary-watermark.js`：`$`、`INTEGRITY_BROKEN`、`post`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/legacy/05-syncbar-longapi.js`：`$`
- `/js/legacy/03-app-main.js` → `/js/main.js`：`$`、`api`、`dirtyCount`、`esc`、`num`、`post`、`setHtml`、`setText`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/air.js`：`$`、`AE_RULES`、`AE_TIP`、`AIR_AERO_MODE`、`AIR_ARMOR_NOTE`、`AIR_LABEL`、`AIR_SIMPLE_PRESETS`、`AMMO_CAT`、`AMMO_PICK_CATS`、`CM_TIPS`、`HAS_PART3D`、`HP_INFO`、`HP_META`、`HP_VIEWS`、`PAY_TIP`、`RACK_LIB`、`_openSeq`、`api`、`appliedChanges`、`bindLoadoutLimit`、`changeFieldCount`、`closeDlg`、`cmCalShow`、`cnLabel`、`esc`、`flushPendingEdits`、`loadoutLimitHtml`、`mode`、`num`、`post`、`refetchData`、`renderTab`、`setHtml`、`setText`、`so`、`toast`、`toastUnitChange`、`updateDirtyBadge`、`warnMountWeight`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo.js`：`$`、`AMMO_CAT`、`AMMO_PAGE`、`AMMO_SHOW_SHARED`、`BOMB_FILTER`、`BOMB_FLAG_CN`、`BULLET_TYPES`、`DART_C`、`DART_LIMITS_DEF`、`DART_MATERIALS`、`EXPLOSIVES`、`FILTER`、`MOD_ONLY`、`RACK_LIB`、`SEEKER_FLDS`、`UNITS`、`UNIT_CACHE`、`_ammoMore`、`_ammoScroll`、`_openSeq`、`api`、`appliedChanges`、`beltNameCn`、`clearSaveError`、`closeDlg`、`cnLabel`、`collectChanges`、`effPreviewHtml`、`esc`、`loadExplosives`、`mode`、`num`、`openAmmoCompare`、`optSelect`、`post`、`prettyStem`、`refreshOrigAfterSave`、`setHtml`、`shotFreqShort`、`showSaveError`、`syncDirtyFromServer`、`tipKey`、`toast`、`toastUnitChange`、`unitTag`、`updateDirtyBadge`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/armor.js`：`$`、`ALERT_ARMOR`、`ARMOR_TIPS`、`BATCH_ERA`、`HAS_PART3D`、`HAS_TURRET_GROUP`、`KIND_NOTE`、`KIND_ORDER`、`KIND_SHORT`、`NOISE_PREFIXES`、`OPT`、`V3OPT`、`WANTPART`、`api`、`appliedChanges`、`closeDlg`、`esc`、`flushPendingEdits`、`matSelect`、`num`、`post`、`refetchData`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/electronics.js`：`$`、`RADAR_MODE`、`RADAR_SIMPLE_PRESETS`、`api`、`appliedChanges`、`bindRadarFieldsPanel`、`bumpDirtyNow`、`currentKind`、`esc`、`flushPendingEdits`、`num`、`post`、`refreshRadarFieldsPanel`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/pages/mesh.js`：`$`、`ARMOR_TIPS`、`BATCH_ERA`、`BUCKET_CN`、`HP_FACTOR`、`KIND_SHORT`、`LAYER_CN`、`LAYER_LEGEND`、`V3`、`V3KEY`、`V3OPT`、`V3SEL`、`V3SHOWN`、`WANTPART`、`api`、`appliedChanges`、`esc`、`flushPendingEdits`、`hpShow`、`matSelect`、`num`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/overview.js`：`$`、`beltNameCn`、`esc`、`num`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/power.js`：`$`、`HP_FACTOR`、`api`、`appliedChanges`、`closeDlg`、`esc`、`hpShow`、`num`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/ship.js`：`$`、`ARMOR_TIPS`、`OPT`、`esc`、`flushPendingEdits`、`num`、`shotFreqShort`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/smoke.js`：`$`、`esc`、`num`
- `/js/legacy/03-app-main.js` → `/js/pages/weight.js`：`$`、`BR_BYM_LABEL`、`esc`、`mode`、`num`
- `/js/legacy/03-app-main.js` → `/js/shared-classic/ammo-utils.js`：`$`、`AMMO_SHOW_SHARED`、`ARMOR_TIPS`、`BULLET_TYPES`、`GUIDANCE_CONVERT_TYPES`、`GUIDANCE_TYPE_CN`、`ROCKET_FLDS`、`api`、`beltNameCn`、`closeDlg`、`cnLabel`、`esc`、`num`、`optSelect`、`post`、`recalcSeg`、`renderTab`、`tipKey`、`toast`、`wname`
- `/js/legacy/03-app-main.js` → `/js/shared-classic/armor-utils.js`：`$`、`HAS_TURRET_GROUP`、`V3OPT`、`esc`
- `/js/legacy/03-app-main.js` → `/js/shared/api.js`：`api`、`post`
- `/js/legacy/03-app-main.js` → `/js/shared/dirty.js`：`dirtyCount`
- `/js/legacy/03-app-main.js` → `/js/shared/dom.js`：`$`、`esc`、`num`、`setHtml`、`setText`、`toast`
- `/js/main.js` → `/js/pages/ammo.js`：`shared`
- `/js/pages/air.js` → `/js/legacy/03-app-main.js`：`airEngineAdvCollect`、`renderAirAero`、`renderAirArmor`、`renderAirPayload`、`renderAirPower`
- `/js/pages/ammo.js` → `/js/legacy/03-app-main.js`：`flushAmmoEdits`、`renderAmmo`、`renderAmmoCatalog`
- `/js/pages/ammo.js` → `/js/shared-classic/ammo-utils.js`：`addAmmoDialog`、`ammoBeltStats`、`ammoUnlockToggle`、`explosivesDialog`、`newBulletDialog`、`openAmmoDistributeDialog`、`propulsionHtml`、`seekerDetailHtml`、`seekerFieldsHtml`
- `/js/pages/armor.js` → `/js/legacy/03-app-main.js`：`renderArmor`
- `/js/pages/armor.js` → `/js/shared-classic/armor-utils.js`：`partWeight`
- `/js/pages/electronics.js` → `/js/legacy/03-app-main.js`：`bindRadarSimple`、`radarFieldsPanelHtml`、`renderElectronics`
- `/js/pages/mesh.js` → `/js/legacy/03-app-main.js`：`renderMesh`
- `/js/pages/overview.js` → `/js/legacy/03-app-main.js`：`renderOverview`
- `/js/pages/power.js` → `/js/legacy/03-app-main.js`：`renderPower`
- `/js/pages/ship.js` → `/js/legacy/03-app-main.js`：`renderShipArmor`、`renderShipWeapons`
- `/js/pages/smoke.js` → `/js/legacy/03-app-main.js`：`renderSmoke`
- `/js/pages/weight.js` → `/js/legacy/03-app-main.js`：`renderBR`
- `/js/shared-classic/ammo-utils.js` → `/js/legacy/03-app-main.js`：`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/air.js`：`ammoPickCat`、`bindAmmo`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/ammo.js`：`bindAmmo`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo`
- `/js/shared-classic/armor-utils.js` → `/js/legacy/03-app-main.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/air.js`：`bindAirInputs`、`cssq`、`part3dTag`
- `/js/shared-classic/armor-utils.js` → `/js/pages/ammo.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/armor.js`：`armorEff`、`bindAirInputs`、`cssq`、`kindOfArmorPart`、`part3dTag`、`sortParts`
- `/js/shared-classic/armor-utils.js` → `/js/pages/electronics.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/mesh.js`：`armorEff`、`kindsFromLayersBuckets`
- `/js/shared-classic/armor-utils.js` → `/js/pages/ship.js`：`sortParts`
- `/js/shared-classic/armor-utils.js` → `/js/shared-classic/ammo-utils.js`：`cssq`

## inline 事件处理器（模板里的 onclick 等，必须是已定义的全局名）

- `airAutoTune`（出现在 `/js/pages/air.js`）
- `airAutoTw`（出现在 `/js/pages/air.js`）
- `applyAirEngineAdv`（出现在 `/js/pages/air.js`）
- `closeCmpBig`（出现在 `/index.html`）
- `cmpBigRotate`（出现在 `/index.html`）
- `customWeaponDialog`（出现在 `/js/pages/air.js`）
- `customWeaponDialog`（出现在 `/js/pages/ammo.js`）
- `eraArmorDecorDialog`（出现在 `/js/pages/air.js`）
- `if`（出现在 `/index.html`）
- `newBeltDialog`（出现在 `/js/pages/ammo.js`）
- `openAmmoDistributeDialog`（出现在 `/js/pages/ammo.js`）
- `rackEditDialog`（出现在 `/js/pages/air.js`）
- `rackEditDialog`（出现在 `/js/pages/ammo.js`）
- `restoreSensors`（出现在 `/js/pages/electronics.js`）

## window shim（过渡期全局出口）

- `window.SYNC_LONG_APIS`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__WT3D_STRUCT_MODE`（定义于 `/js/pages/mesh.js`）
- `window.__WT3D_STRUCT_ON`（定义于 `/js/pages/mesh.js`）
- `window.__WTSHARED`（定义于 `/js/main.js`）
- `window.__WTV`（定义于 `/js/legacy/01-boot-version-errbar.js`）
- `window.__bootT0`（定义于 `/js/legacy/03-app-main.js`）
- `window.__verDriftShown`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wlConvert`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wlHideHelp`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wlShowHelp`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wtSyncGet`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncHide`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncPaint`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncShow`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window._metaDone`（定义于 `/js/legacy/03-app-main.js`）
- `window._status`（定义于 `/js/legacy/03-app-main.js`）
- `window.api`（定义于 `/js/shared/api.js`）
- `window.apiSync`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.dirtyCount`（定义于 `/js/shared/dirty.js`）
- `window.installDisabledReason`（定义于 `/js/shared/dirty.js`）
- `window.toast`（定义于 `/js/shared/dom.js`）
- `window.updateDirtyBadge`（定义于 `/js/shared/dirty.js`）
