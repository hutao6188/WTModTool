# 全局 API 面（GLOBAL-API）

> 自动生成：`python tools/check_web_surface.py --generate`（不要手改本文件，改完代码重新生成）。
> 机器可读版：`web/js/global-api.json`。校验：`python tools/check_web_surface.py`。

层级与加载顺序（**铁律**）：

```
/js/legacy/01-boot-version-errbar.js
/js/legacy/02-i18n-switcher.js
/js/legacy/03-app-main.js
/js/legacy/06-collect.js
/js/shared-classic/armor-utils.js
/js/shared-classic/ammo-utils.js
/js/legacy/04-glossary-watermark.js
/js/legacy/05-syncbar-longapi.js
```

> ESM 页面由 `main.js` 静态 import（顺序见下一节），不再出现在上面的经典脚本顺序里。

## 文件与对外暴露

| 文件 | 类别 | 行数 | 对外暴露（顶层函数/变量） |
|---|---|---:|---|
| `/js/legacy/01-boot-version-errbar.js` | legacy | 21 | — |
| `/js/legacy/02-i18n-switcher.js` | legacy | 8 | — |
| `/js/legacy/03-app-main.js` | legacy | 3088 | `$`、`AE_RULES`、`AE_TIP`、`AIR_AERO_MODE`、`AIR_ARMOR_NOTE`、`AIR_LABEL`、`AIR_SIMPLE_PRESETS`、`ALERT_ARMOR`、`AMMO_CAT`、`AMMO_PAGE`、`AMMO_PICK_CATS`、`AMMO_SHOW_SHARED`、`AMMO_SUFFIX_CN`、`API_DEBUG_ON`、`API_TIMEOUT_MS`、`ARMOR_MATERIALS`、`ARMOR_TIPS`、`BATCH_ERA`、`BOMB_FILTER`、`BOMB_FLAG_CN`、`BR_BYM_LABEL`、`BUCKET_CN`、`BULLET_TYPES`、`CHANGE_ID_KEYS`、`CMP`、`CMP_BIG_KEY`、`CMP_BRANCH_CN`、`CMP_CHARTS`、`CMP_COLORS`、`CMP_COUNTRIES`、`CMP_COUNTRY_FULL`、`CMP_DIFF_ON`、`CMP_DIST_CAP`、`CMP_KIND_CN`、`CMP_KLINE`、`CMP_LIB`、`CMP_LIB_ERR`、`CMP_LIB_REASON`、`CMP_LIB_STALE`、`CMP_LINEDIFFS`、`CMP_MAX`、`CMP_PICK_N`、`CMP_POOL`、`CMP_SLOPE`、`CMP_TREE_PICK`、`CMP_YAW0`、`CM_CAL_FACTOR`、`CM_TIPS`、`COUNTRY_ABBR`、`COUNTRY_CN`、`CROSS_UNITS`、`DART_C`、`DART_LIMITS_DEF`、`DART_MATERIALS`、`EXPLOSIVES`、`FILTER`、`FLAG_LIST`、`FLAG_MAIN_CODES`、`GUIDANCE_CONVERT_TYPES`、`GUIDANCE_TARGETS`、`GUIDANCE_TYPE_CN`、`HAS_PART3D`、`HAS_TURRET_GROUP`、`HP_FACTOR`、`HP_INFO`、`HP_META`、`HP_VIEWS`、`INTEGRITY_BROKEN`、`KIND2TYPE`、`KIND_CN`、`KIND_NOTE`、`KIND_ORDER`、`KIND_SHORT`、`KIND_TABS`、`LAYER_CN`、`LAYER_LEGEND`、`LAYOUTS`、`LAYOUTS_LOADING`、`LINK_GROUP_TABS`、`LINK_PANEL_REFRESH`、`MODS_PENDING`、`MOD_ONLY`、`NLB_ON`、`NOISE_PREFIXES`、`OPT`、`PAY_TIP`、`PENDING`、`PENDING_OP_CN`、`RACK_LIB`、`RADAR_MODE`、`RADAR_SIMPLE_PRESETS`、`ROCKET_FLDS`、`ROMAN`、`SEEKER_FLDS`、`SHOW_PLACEHOLDER`、`SLOW_NAMES`、`TAB_GROUPS`、`TAB_GROUP_OF`、`TREE_COL`、`TREE_FLAG`、`TREE_FLAG_KEY`、`UNITS`、`UNIT_CACHE`、`V3`、`V3KEY`、`V3OPT`、`V3SEL`、`V3SHOWN`、`VIEW`、`WANTPART`、`WARM_LABELS`、`WN`、`W_KEY_PREFIXES`、`_STALE_LINKS`、`_TOAST_BUSY`、`_TOAST_Q`、`_UMAP`、`_ammoMore`、`_ammoScroll`、`_apiRaw`、`_barProgPct`、`_dirtySyncTimer`、`_flushInFlight`、`_loadState`、`_openSeq`、`_pollBusy`、`_refreshStaleLinks`、`_saveState`、`_slowBegin`、`_slowBox`、`_slowEnd`、`_slowName`、`_slowSt`、`_slowStop`、`_slowTick`、`_staleLinksForTab`、`_toastNext`、`addApplied`、`afterSave`、`ammoEffect`、`api`、`appliedChanges`、`applyTheme`、`applyTreeFlagBg`、`beltNameCn`、`bindAmmoCompare`、`bindAmmoCompareSteps`、`bulkEditDialog`、`bumpDirtyNow`、`changeFieldCount`、`clearSaveError`、`closeDlg`、`cmCalShow`、`cmCalStore`、`cmpBackToVehicleTree`、`cmpRAF`、`cmpSelectCountry`、`cmpTakeTreeUnit`、`cnLabel`、`curKind`、`currentKind`、`dirtyCount`、`dirtyDebounce`、`dirtyParts`、`dirtySeeded`、`discardDraft`、`effParts`、`effPreviewHtml`、`enhanceNumInputs`、`esc`、`explosiveStrength`、`flushPendingEdits`、`foldHints`、`groupTabs`、`hpShow`、`hpStore`、`installDisabledReason`、`invalidateClientCaches`、`isPlaceholderUnit`、`loadExplosives`、`loadFieldOptions`、`loadMaterials`、`loadUnits`、`loadWeaponNames`、`matSelect`、`mode`、`nlbState`、`num`、`numDecimals`、`onSaveDraftResponse`、`openAmmoCompare`、`openFactoryResetDialog`、`openHistoryDialog`、`openPendingPanel`、`openUnit`、`optSelect`、`pendingGroups`、`pendingRowHtml`、`phVisible`、`placeholderCount`、`poll`、`pollBody`、`pollTimer`、`post`、`prettyStem`、`recalcSeg`、`refetchData`、`refreshAfterPendingChange`、`refreshOrigAfterSave`、`renderPendingPanel`、`renderTab`、`renderTabGroups`、`renderTabs`、`restoreDraft`、`restoreVehicle`、`revertPendingAll`、`revertPendingOne`、`scheduleDirtySync`、`setApplied`、`setBtnBusy`、`setHtml`、`setMode`、`setModsPending`、`setText`、`setView`、`shotFreqShort`、`showDetail`、`showNotReadyBanner`、`showSaveError`、`showTree`、`so`、`syncDirtyFromServer`、`syncDraftFromStatus`、`syncRail`、`tabGroup`、`tabGroupOf`、`tabsOfKind`、`tipKey`、`toast`、`toastUnitChange`、`trText`、`unitTag`、`updateCrumbs`、`updateDirtyBadge`、`updateDraftUi`、`warnMountWeight`、`wname` |
| `/js/legacy/04-glossary-watermark.js` | legacy | 235 | `GLOSSARY_TIPS`、`applyGlossaryTips` |
| `/js/legacy/05-syncbar-longapi.js` | legacy | 95 | — |
| `/js/legacy/06-collect.js` | legacy | 657 | `collectChanges`、`refreshModsPending` |
| `/js/main.js` | shim | 92 | `VERSION`、`boot`、`readyPromise`、`readyResolve`、`shared` |
| `/js/pages/air-dialogs.js` | page | 739 | `eraArmorDecorDialog`、`modAmmoDialog`、`nestRackDialog`、`newHardpointAmmoDialog`、`newRackDialog`、`presetAddAmmoDialog`、`rackEditDialog`、`rackSetAmmoDialog`、`replaceAmmoDialog` |
| `/js/pages/air-engine.js` | page | 359 | `_aeRead`、`airAutoTune`、`airAutoTw`、`airEngineAdvCollect`、`airEngineAdvHints`、`airEngineAdvHtml`、`airEngineHtml`、`applyAirEngineAdv`、`bindAirEngineAdv` |
| `/js/pages/air-hardpoints.js` | page | 756 | `_hpChip`、`_hpDelBtn`、`bindHardpoints`、`hardpointRow`、`hardpointsHtml`、`hpAmmoCount`、`hpApplyView`、`hpBindView`、`hpBuildInfo`、`hpItemCardHtml`、`hpItemIcon`、`hpItemName`、`hpMatrixExpHtml`、`hpMatrixHtml`、`hpSmooth`、`hpTierMeta`、`rackDragEditorHtml`、`renderHardpointMap` |
| `/js/pages/air.js` | page | 769 | `airAeroDialectHtml`、`airAeroHtml`、`airAeroRow`、`airCn`、`airFuelHtml`、`airGroupsHtml`、`airHeadHtml`、`airPerfHtml`、`airSimpleHtml`、`airSkinPartsHtml`、`bindAirPerf`、`bindAirSimple`、`bindLoadoutLimit`、`cmKindOf`、`countermeasureHtml`、`countermeasuresHtml`、`loadAirThen`、`loadoutLimitHtml`、`matEqText`、`payRow`、`payloadHtml`、`reloadAirPayload`、`renderAirAero`、`renderAirArmor`、`renderAirCm`、`renderAirPayload`、`renderAirPower`、`skinMatHtml` |
| `/js/pages/ammo-catalog.js` | page | 659 | `_ammoMoreClick`、`addVariantDialog`、`ammoGridHtml`、`ammoItemBody`、`ammoItemHtml`、`ammoVariantHtml`、`bindAmmoCatalog`、`bombFlagTags`、`cwDel`、`cwRestoreLast`、`findAmmoItem`、`flushAmmoEdits`、`mountVariantDialog`、`normalizeAmmoCatalog`、`openAmmoEditor`、`reloadAmmoCatalog`、`renderAmmoCatalog`、`torpedoReadonlyHtml` |
| `/js/pages/ammo-create.js` | page | 673 | `addAmmoDialog`、`customWeaponDialog`、`openAmmoDistributeDialog` |
| `/js/pages/ammo-dialogs.js` | page | 182 | `explosivesDialog`、`newBeltDialog`、`newBulletDialog` |
| `/js/pages/ammo-editors.js` | page | 158 | `aeroModeSet`、`propulsionHtml`、`seekerDetailHtml`、`seekerFieldsHtml` |
| `/js/pages/ammo.js` | page | 619 | `ammoBeltShared`、`ammoBeltStats`、`ammoBeltUsable`、`ammoGunHasModTree`、`ammoUnlockToggle`、`ammoWeaponCards`、`beltHtml`、`bindDarts`、`bulletEditorHtml`、`collectDarts`、`dartBlockHtml`、`dartLimits`、`dartMaterialCn`、`guidanceNeedTags`、`loPenetration`、`renderAmmo`、`stowageCardHtml` |
| `/js/pages/armor.js` | page | 407 | `ARMOR_LIMIT`、`armorGroupRow`、`armorPartRow`、`batchDialog`、`cnPart`、`isNoisePart`、`partWeight`、`pushKinds`、`renderArmor`、`treeHtml` |
| `/js/pages/backup.js` | page | 123 | `crossNationDialog`、`duplicateDialog` |
| `/js/pages/changelog.js` | page | 766 | `CHANGELOG_PAGES`、`CL_DETAIL_RETURN`、`CL_PAGE`、`clDetailClose`、`clDetailOpen`、`clDetailOpen_`、`clGoPage`、`clI18nArr`、`clI18nText`、`clLang`、`clPageBody`、`clPageDetail`、`renderChangelog`、`showChangelog` |
| `/js/pages/compare-3d.js` | page | 394 | `bindCmp3dHover`、`closeCmpBig`、`cmpBigRotate`、`cmpSurfSection`、`cmpSurface3d`、`cmpSurface3dOverlay`、`cmpSurfaceBars`、`openCmpBig` |
| `/js/pages/compare-charts.js` | page | 622 | `cmpAngChart`、`cmpAngleBar`、`cmpChartCard`、`cmpDistBar`、`cmpDistChart`、`cmpKlineBody`、`cmpKlineDiffHtml`、`cmpKlineSection`、`cmpLegendHtml`、`cmpLineDiffHtml`、`cmpLineSvg`、`cmpNormSection`、`cmpTrajChart`、`renderCmpBody`、`scheduleCmpBody`、`syncCmpDistUI` |
| `/js/pages/compare-data.js` | page | 658 | `addCmpSel`、`cmp3dAttrs`、`cmp3dGeom`、`cmpBest`、`cmpCandList`、`cmpCoefAt`、`cmpCountryOfBelt`、`cmpDistMax`、`cmpFirstNum`、`cmpHeatColor`、`cmpHeatText`、`cmpHeatmap`、`cmpHitpoints`、`cmpIcon`、`cmpMaxDistOf`、`cmpN`、`cmpNiceMax`、`cmpNormalize`、`cmpNum`、`cmpNumRow`、`cmpPen`、`cmpPenAt`、`cmpRowHtml`、`cmpSeriesColor`、`cmpSlopeGroups`、`cmpSlopeM`、`cmpSlopeModel`、`cmpSlopePreset`、`cmpSurfCtx`、`cmpTextRow`、`cmpTraj`、`delCmpSel`、`ensureCmpPool`、`ensureCmpSlope`、`renderCmpCands`、`renderCmpSel`、`updateCmpAngle` |
| `/js/pages/compare-hover.js` | page | 256 | `bindCmpChartHover`、`bindCmpKlineDiffHover`、`bindCmpKlineHover`、`bindCmpLineDiffHover` |
| `/js/pages/compare-picker.js` | page | 611 | `bindVehicleControls`、`cmpCountryCardHtml`、`cmpCountryCounts`、`cmpCountrySectionHtml`、`cmpCountryUnits`、`cmpFocusTreeUnit`、`cmpGroupHasUnit`、`cmpLoadUnitAmmoFilter`、`cmpOpenAmmoLibrary`、`cmpPickVehicles`、`cmpPrepareTreePick`、`cmpTreeBar`、`cmpVehicleList`、`enterCmpAmmoStep`、`pickCmpVehicle`、`renderAmmoCompare`、`renderCmpAmmoPicker`、`renderCmpCountries`、`renderCmpPickPage`、`renderCmpVList`、`renderCmpVehicles` |
| `/js/pages/economy.js` | page | 37 | `F`、`T`、`fmt`、`renderEconomy` |
| `/js/pages/electronics-radar.js` | page | 289 | `avionicsHtml`、`bindRadarFieldsPanel`、`radarFieldsPanelHtml`、`refreshRadarFieldsPanel` |
| `/js/pages/electronics.js` | page | 609 | `apsHtml`、`bindRadarSimple`、`devicesHtml`、`electronicsHtml`、`fillRadarSources`、`radarSimpleHtml`、`refreshElectronicsRow`、`renderElectronics`、`restoreSensors` |
| `/js/pages/mesh.js` | page | 701 | `bindV3PanelInputs`、`bindV3Shell`、`layerTag`、`qColor`、`renderMesh`、`syncV3Chips`、`v3Legend`、`v3List`、`v3Panel`、`v3PushFilters`、`v3Select`、`v3Shell`、`wait3D` |
| `/js/pages/overview.js` | page | 280 | `renderOverview`、`unitCardDialog` |
| `/js/pages/power.js` | page | 182 | `overheatDialog`、`powerFieldsHtml`、`renderPower`、`zoOpt` |
| `/js/pages/settings.js` | page | 455 | `flagCodeOfCountry`、`flagGridHtml`、`loadFlagList`、`openSettingsDialog`、`saveTreeFlag`、`treeFlagCode`、`viewErrorLog` |
| `/js/pages/ship.js` | page | 256 | `bindShipInputs`、`oldShipArmorHtml`、`oldShipWeaponsHtml`、`renderShipArmor`、`renderShipWeapons`、`shipCn`、`shipGroupRow`、`shipGuard`、`shipPartRow`、`shipShellRowHtml`、`shipWeaponsHtml` |
| `/js/pages/smoke.js` | page | 74 | `renderSmoke` |
| `/js/pages/tech.js` | page | 679 | `applyViewUI`、`bindCrossStrip`、`bindTreeClicks`、`buildFilters`、`crossCountryName`、`crossKindName`、`crossKindOf`、`crossMetaLine`、`crossRemoveUnit`、`crossUnitImg`、`crossUnitMatches`、`crossUnitsStripHtml`、`isTtCollapsed`、`layoutCountry`、`layoutFor`、`loadCrossUnits`、`loadLayouts`、`openCrossManage`、`openGroupPopup`、`rankLabel`、`renderUnitList`、`renderUnits`、`setTtCollapsed`、`setUnitView`、`techTreeCountryPicker`、`techTreeHtml`、`ttColKey`、`unitById`、`unitIndex`、`unitListHtml` |
| `/js/pages/weight.js` | page | 126 | `brBaseTitle`、`brHtml`、`renderBR` |
| `/js/shared/api.js` | shim | 42 | `api`、`getText`、`legacyApi`、`post` |
| `/js/shared/damage-effects.js` | shim | 188 | `T`、`_bound`、`_onDone`、`askOk`、`bindDamageEffects`、`deClick`、`deFmtNum`、`deFxEditorHtml`、`deIncomingRow`、`deInput`、`deOpsHtml`、`deRuleRow`、`deTargetInput` |
| `/js/shared/dirty.js` | shim | 35 | `dirtyCount`、`hasDirty`、`installBlockedReason`、`refreshBadge` |
| `/js/shared/dom.js` | shim | 54 | `$`、`$$`、`esc`、`num`、`setHtml`、`setText`、`toast`、`visible` |
| `/js/shared/glossary.js` | shim | 425 | `DOMAIN_KEYS`、`DOMAIN_NAME_CN`、`FIELD_SEL`、`TAB_DOMAIN`、`_activeDomain`、`_bindOnce`、`_bumpRecent`、`_byKey`、`_cardHtml`、`_cardTimer`、`_currentDomain`、`_currentTab`、`_data`、`_decorateInputs`、`_domainLabel`、`_ensureModal`、`_esc`、`_favs`、`_find`、`_jumpTo`、`_lastCardSig`、`_listenersBound`、`_loadPromise`、`_query`、`_recents`、`_renderDomainChips`、`_renderList`、`_saveList`、`_store`、`_updateCard`、`_validateGlossEl`、`_valueOf`、`_visibleControls`、`closeGlossary`、`initGlossary`、`loadGlossary`、`openGlossary`、`tr` |
| `/js/shared/i18n.js` | shim | 40 | `apply`、`lang`、`setLang`、`t` |
| `/js/shared/install-progress.js` | shim | 301 | `$id`、`L`、`LABELS`、`_escHtml`、`close`、`closeTimer`、`ensureJobButtons`、`jobActive`、`jobCancelWanted`、`jobId`、`lastBusy`、`lastStage`、`open`、`openedAt`、`paint`、`paintJob`、`runJob`、`setJobButtons`、`showJobError`、`update` |
| `/js/shared/state.js` | shim | 44 | `filter`、`kind`、`opt`、`readGlobal`、`tab`、`unit`、`units`、`valueOf` |
| `/js/shared-classic/ammo-utils.js` | shared-classic | 288 | `ammoPickCat`、`bindAmmo`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo` |
| `/js/shared-classic/armor-utils.js` | shared-classic | 84 | `armorEff`、`bindAirInputs`、`cssq`、`kindOfArmorPart`、`kindOfSub`、`kindsFromLayersBuckets`、`part3dTag`、`sortParts` |

## 页与总行数（同 page 拆成多个文件时的合计）

| page id | 文件数 | 总行数 |
|---|---:|---:|
| `air` | 4 | 2623 |
| `ammo` | 5 | 2291 |
| `armor` | 1 | 407 |
| `backup` | 1 | 123 |
| `changelog` | 1 | 766 |
| `compare` | 5 | 2541 |
| `economy` | 1 | 37 |
| `electronics` | 2 | 898 |
| `mesh` | 1 | 701 |
| `overview` | 1 | 280 |
| `power` | 1 | 182 |
| `settings` | 1 | 455 |
| `ship` | 1 | 256 |
| `smoke` | 1 | 74 |
| `tech` | 1 | 679 |
| `weight` | 1 | 126 |

## ESM 页面与 import 顺序（main.js 静态 import，顺序即执行顺序）

| 顺序 | 文件 | page id | export 数 | import 自 |
|---:|---|---|---:|---|
| 1 | `/js/pages/economy.js` | economy | 1 | `/js/shared/dom.js` |
| 2 | `/js/pages/ammo.js` | ammo | 17 | `/js/pages/ammo-catalog.js` |
| 3 | `/js/pages/ammo-catalog.js` | ammo | 18 | — |
| 4 | `/js/pages/ammo-editors.js` | ammo | 4 | — |
| 5 | `/js/pages/ammo-dialogs.js` | ammo | 3 | — |
| 6 | `/js/pages/ammo-create.js` | ammo | 3 | `/js/pages/ammo-catalog.js` |
| 7 | `/js/pages/armor.js` | armor | 9 | — |
| 8 | `/js/pages/air.js` | air | 28 | `/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js` |
| 9 | `/js/pages/air-hardpoints.js` | air | 17 | `/js/pages/air-dialogs.js`、`/js/pages/air.js` |
| 10 | `/js/pages/air-dialogs.js` | air | 9 | `/js/pages/air.js` |
| 11 | `/js/pages/air-engine.js` | air | 9 | `/js/pages/air.js` |
| 12 | `/js/pages/mesh.js` | mesh | 13 | — |
| 13 | `/js/pages/ship.js` | ship | 11 | — |
| 14 | `/js/pages/power.js` | power | 4 | — |
| 15 | `/js/pages/smoke.js` | smoke | 1 | — |
| 16 | `/js/pages/electronics.js` | electronics | 8 | `/js/pages/electronics-radar.js` |
| 17 | `/js/pages/electronics-radar.js` | electronics | 4 | `/js/pages/electronics.js` |
| 18 | `/js/pages/weight.js` | weight | 3 | — |
| 19 | `/js/pages/overview.js` | overview | 2 | — |
| 20 | `/js/pages/settings.js` | settings | 7 | — |
| 21 | `/js/pages/backup.js` | backup | 2 | — |
| 22 | `/js/pages/changelog.js` | changelog | 11 | — |
| 23 | `/js/pages/tech.js` | tech | 30 | — |
| 24 | `/js/pages/compare-data.js` | compare | 37 | `/js/pages/compare-charts.js` |
| 25 | `/js/pages/compare-charts.js` | compare | 16 | `/js/pages/compare-3d.js`、`/js/pages/compare-data.js`、`/js/pages/compare-hover.js` |
| 26 | `/js/pages/compare-3d.js` | compare | 8 | `/js/pages/compare-charts.js`、`/js/pages/compare-data.js` |
| 27 | `/js/pages/compare-hover.js` | compare | 4 | `/js/pages/compare-data.js` |
| 28 | `/js/pages/compare-picker.js` | compare | 21 | `/js/pages/compare-charts.js`、`/js/pages/compare-data.js` |

> 规则：ESM 页面只能 import 同一 page id 的文件；跨 page id 的 import 一律 FAIL。
> `window.*` 别名是过渡期契约（inline onclick / legacy 经典脚本按全局名调用），
> 每个别名的提供者记在下面 shim 一节；别名无引用后由清理批次删除。

## 符号明细（谁定义 / 谁调用 / 何时可删）

| 符号 | 定义处 | 类别 | 被谁调用 | 何时可删 |
|---|---|---|---|---|
| `$` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/legacy/05-syncbar-longapi.js`、`/js/legacy/06-collect.js`、`/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo-editors.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/backup.js`、`/js/pages/changelog.js`、`/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js`、`/js/pages/economy.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared-classic/armor-utils.js`、`/js/shared/damage-effects.js`、`/js/shared/dom.js`、`/js/shared/glossary.js`、`/js/shared/install-progress.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AE_RULES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-engine.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AE_TIP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-engine.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_AERO_MODE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_ARMOR_NOTE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_LABEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AIR_SIMPLE_PRESETS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ALERT_ARMOR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_CAT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_PAGE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_PICK_CATS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_SHOW_SHARED` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `AMMO_SUFFIX_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `API_DEBUG_ON` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `API_TIMEOUT_MS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ARMOR_MATERIALS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ARMOR_TIPS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js`、`/js/pages/ship.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BATCH_ERA` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BOMB_FILTER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BOMB_FLAG_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BR_BYM_LABEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/weight.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BUCKET_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `BULLET_TYPES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CHANGE_ID_KEYS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_BIG_KEY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-3d.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_BRANCH_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_CHARTS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js`、`/js/pages/compare-hover.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COLORS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COUNTRIES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js`、`/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_COUNTRY_FULL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_DIFF_ON` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_DIST_CAP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_KIND_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_KLINE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js`、`/js/pages/compare-hover.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_ERR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_REASON` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LIB_STALE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_LINEDIFFS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js`、`/js/pages/compare-hover.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_MAX` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_PICK_N` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_POOL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_SLOPE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js`、`/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_TREE_PICK` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CMP_YAW0` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-3d.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CM_CAL_FACTOR` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CM_TIPS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `COUNTRY_ABBR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `COUNTRY_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js`、`/js/pages/settings.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `CROSS_UNITS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_C` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_LIMITS_DEF` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `DART_MATERIALS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `EXPLOSIVES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-dialogs.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FILTER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js`、`/js/pages/compare-picker.js`、`/js/pages/settings.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FLAG_LIST` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `FLAG_MAIN_CODES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GLOSSARY_TIPS` | `/js/legacy/04-glossary-watermark.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GUIDANCE_CONVERT_TYPES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GUIDANCE_TARGETS` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `GUIDANCE_TYPE_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HAS_PART3D` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HAS_TURRET_GROUP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/shared-classic/armor-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_FACTOR` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_INFO` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-hardpoints.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_META` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-hardpoints.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `HP_VIEWS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-hardpoints.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `INTEGRITY_BROKEN` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND2TYPE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_NOTE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_ORDER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_SHORT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `KIND_TABS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYER_CN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYER_LEGEND` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYOUTS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LAYOUTS_LOADING` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LINK_GROUP_TABS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `LINK_PANEL_REFRESH` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `MODS_PENDING` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `MOD_ONLY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `NLB_ON` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `NOISE_PREFIXES` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `OPT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/ship.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PAY_TIP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PENDING` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `PENDING_OP_CN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RACK_LIB` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RADAR_MODE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `RADAR_SIMPLE_PRESETS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ROCKET_FLDS` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ROMAN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `SEEKER_FLDS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-editors.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `SHOW_PLACEHOLDER` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `SLOW_NAMES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TAB_GROUPS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TAB_GROUP_OF` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_COL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_FLAG` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `TREE_FLAG_KEY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `UNITS` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js`、`/js/pages/backup.js`、`/js/pages/compare-picker.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `UNIT_CACHE` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3KEY` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3OPT` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js`、`/js/shared-classic/armor-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3SEL` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `V3SHOWN` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `VIEW` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WANTPART` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WARM_LABELS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `WN` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `W_KEY_PREFIXES` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_STALE_LINKS` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_TOAST_BUSY` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_TOAST_Q` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_UMAP` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_aeRead` | `/js/pages/air-engine.js` | module-page | — |  |
| `_ammoMore` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_ammoMoreClick` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `_ammoScroll` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_apiRaw` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_barProgPct` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_dirtySyncTimer` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_flushInFlight` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_hpChip` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `_hpDelBtn` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `_loadState` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_openSeq` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_pollBusy` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_refreshStaleLinks` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_saveState` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowBegin` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowBox` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowEnd` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowName` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowSt` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowStop` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_slowTick` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_staleLinksForTab` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `_toastNext` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `addAmmoDialog` | `/js/pages/ammo-create.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `addApplied` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `addCmpSel` | `/js/pages/compare-data.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `addVariantDialog` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `aeroModeSet` | `/js/pages/ammo-editors.js` | module-page | — |  |
| `afterSave` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `airAeroDialectHtml` | `/js/pages/air.js` | module-page | — |  |
| `airAeroHtml` | `/js/pages/air.js` | module-page | — |  |
| `airAeroRow` | `/js/pages/air.js` | module-page | — |  |
| `airAutoTune` | `/js/pages/air-engine.js` | module-page | — |  |
| `airAutoTw` | `/js/pages/air-engine.js` | module-page | — |  |
| `airCn` | `/js/pages/air.js` | module-page | — |  |
| `airEngineAdvCollect` | `/js/pages/air-engine.js` | module-page | `/js/legacy/06-collect.js` |  |
| `airEngineAdvHints` | `/js/pages/air-engine.js` | module-page | — |  |
| `airEngineAdvHtml` | `/js/pages/air-engine.js` | module-page | — |  |
| `airEngineHtml` | `/js/pages/air-engine.js` | module-page | `/js/pages/air.js` |  |
| `airFuelHtml` | `/js/pages/air.js` | module-page | — |  |
| `airGroupsHtml` | `/js/pages/air.js` | module-page | — |  |
| `airHeadHtml` | `/js/pages/air.js` | module-page | — |  |
| `airPerfHtml` | `/js/pages/air.js` | module-page | — |  |
| `airSimpleHtml` | `/js/pages/air.js` | module-page | — |  |
| `airSkinPartsHtml` | `/js/pages/air.js` | module-page | — |  |
| `ammoBeltShared` | `/js/pages/ammo.js` | module-page | — |  |
| `ammoBeltStats` | `/js/pages/ammo.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `ammoBeltUsable` | `/js/pages/ammo.js` | module-page | — |  |
| `ammoEffect` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-data.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ammoGridHtml` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `ammoGunHasModTree` | `/js/pages/ammo.js` | module-page | — |  |
| `ammoItemBody` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `ammoItemHtml` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `ammoPickCat` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air-dialogs.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `ammoUnlockToggle` | `/js/pages/ammo.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `ammoVariantHtml` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `ammoWeaponCards` | `/js/pages/ammo.js` | module-page | — |  |
| `api` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/legacy/06-collect.js`、`/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/backup.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/tech.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/api.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `appliedChanges` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyAirEngineAdv` | `/js/pages/air-engine.js` | module-page | — |  |
| `applyGlossaryTips` | `/js/legacy/04-glossary-watermark.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyTheme` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyTreeFlagBg` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/settings.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `applyViewUI` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `apsHtml` | `/js/pages/electronics.js` | module-page | — |  |
| `armorEff` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js`、`/js/pages/mesh.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `armorGroupRow` | `/js/pages/armor.js` | module-page | — |  |
| `armorPartRow` | `/js/pages/armor.js` | module-page | — |  |
| `avionicsHtml` | `/js/pages/electronics-radar.js` | module-page | `/js/pages/electronics.js` |  |
| `batchDialog` | `/js/pages/armor.js` | module-page | — |  |
| `beltHtml` | `/js/pages/ammo.js` | module-page | — |  |
| `beltNameCn` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/pages/overview.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindAirEngineAdv` | `/js/pages/air-engine.js` | module-page | `/js/pages/air.js` |  |
| `bindAirInputs` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bindAirPerf` | `/js/pages/air.js` | module-page | — |  |
| `bindAirSimple` | `/js/pages/air.js` | module-page | — |  |
| `bindAmmo` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bindAmmoCatalog` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `bindAmmoCompare` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindAmmoCompareSteps` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bindCmp3dHover` | `/js/pages/compare-3d.js` | module-page | `/js/pages/compare-charts.js` |  |
| `bindCmpChartHover` | `/js/pages/compare-hover.js` | module-page | `/js/pages/compare-charts.js` |  |
| `bindCmpKlineDiffHover` | `/js/pages/compare-hover.js` | module-page | `/js/pages/compare-charts.js` |  |
| `bindCmpKlineHover` | `/js/pages/compare-hover.js` | module-page | `/js/pages/compare-charts.js` |  |
| `bindCmpLineDiffHover` | `/js/pages/compare-hover.js` | module-page | `/js/pages/compare-charts.js` |  |
| `bindCrossStrip` | `/js/pages/tech.js` | module-page | — |  |
| `bindDarts` | `/js/pages/ammo.js` | module-page | — |  |
| `bindHardpoints` | `/js/pages/air-hardpoints.js` | module-page | `/js/pages/air.js` |  |
| `bindLoadoutLimit` | `/js/pages/air.js` | module-page | — |  |
| `bindRadarFieldsPanel` | `/js/pages/electronics-radar.js` | module-page | `/js/pages/electronics.js` |  |
| `bindRadarSimple` | `/js/pages/electronics.js` | module-page | `/js/pages/electronics-radar.js` |  |
| `bindShipInputs` | `/js/pages/ship.js` | module-page | — |  |
| `bindTreeClicks` | `/js/pages/tech.js` | module-page | — |  |
| `bindV3PanelInputs` | `/js/pages/mesh.js` | module-page | — |  |
| `bindV3Shell` | `/js/pages/mesh.js` | module-page | — |  |
| `bindVehicleControls` | `/js/pages/compare-picker.js` | module-page | — |  |
| `bombEditorHtml` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air-dialogs.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `bombFlagTags` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `brBaseTitle` | `/js/pages/weight.js` | module-page | — |  |
| `brHtml` | `/js/pages/weight.js` | module-page | — |  |
| `buildFilters` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js`、`/js/legacy/04-glossary-watermark.js` |  |
| `bulkEditDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `bulletEditorHtml` | `/js/pages/ammo.js` | module-page | — |  |
| `bumpDirtyNow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `changeFieldCount` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/air-hardpoints.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `clDetailClose` | `/js/pages/changelog.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `clDetailOpen` | `/js/pages/changelog.js` | module-page | — |  |
| `clDetailOpen_` | `/js/pages/changelog.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `clGoPage` | `/js/pages/changelog.js` | module-page | — |  |
| `clI18nArr` | `/js/pages/changelog.js` | module-page | — |  |
| `clI18nText` | `/js/pages/changelog.js` | module-page | — |  |
| `clLang` | `/js/pages/changelog.js` | module-page | — |  |
| `clPageBody` | `/js/pages/changelog.js` | module-page | — |  |
| `clPageDetail` | `/js/pages/changelog.js` | module-page | — |  |
| `clearSaveError` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `closeCmpBig` | `/js/pages/compare-3d.js` | module-page | — |  |
| `closeDlg` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/armor.js`、`/js/pages/changelog.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/tech.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmCalShow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmCalStore` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/06-collect.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmKindOf` | `/js/pages/air.js` | module-page | — |  |
| `cmp3dAttrs` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js` |  |
| `cmp3dGeom` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js` |  |
| `cmpAngChart` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpAngleBar` | `/js/pages/compare-charts.js` | module-page | `/js/pages/compare-picker.js` |  |
| `cmpBackToVehicleTree` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpBest` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpBigRotate` | `/js/pages/compare-3d.js` | module-page | — |  |
| `cmpCandList` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-picker.js` |  |
| `cmpChartCard` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpCoefAt` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js` |  |
| `cmpCountryCardHtml` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpCountryCounts` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpCountryOfBelt` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-picker.js` |  |
| `cmpCountrySectionHtml` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpCountryUnits` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpDistBar` | `/js/pages/compare-charts.js` | module-page | `/js/pages/compare-picker.js` |  |
| `cmpDistChart` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpDistMax` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpFirstNum` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpFocusTreeUnit` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `cmpGroupHasUnit` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpHeatColor` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpHeatText` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpHeatmap` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js` |  |
| `cmpHitpoints` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpIcon` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpKlineBody` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpKlineDiffHtml` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpKlineSection` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpLegendHtml` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpLineDiffHtml` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpLineSvg` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpLoadUnitAmmoFilter` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpMaxDistOf` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpN` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-hover.js`、`/js/pages/compare-picker.js` |  |
| `cmpNiceMax` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js`、`/js/pages/compare-hover.js` |  |
| `cmpNormSection` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpNormalize` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpNum` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-hover.js`、`/js/pages/compare-picker.js` |  |
| `cmpNumRow` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpOpenAmmoLibrary` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpPen` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js` |  |
| `cmpPenAt` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-hover.js` |  |
| `cmpPickVehicles` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cmpPrepareTreePick` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `cmpRAF` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpRowHtml` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpSelectCountry` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpSeriesColor` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js`、`/js/pages/compare-charts.js` |  |
| `cmpSlopeGroups` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpSlopeM` | `/js/pages/compare-data.js` | module-page | — |  |
| `cmpSlopeModel` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpSlopePreset` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpSurfCtx` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-3d.js` |  |
| `cmpSurfSection` | `/js/pages/compare-3d.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpSurface3d` | `/js/pages/compare-3d.js` | module-page | — |  |
| `cmpSurface3dOverlay` | `/js/pages/compare-3d.js` | module-page | — |  |
| `cmpSurfaceBars` | `/js/pages/compare-3d.js` | module-page | — |  |
| `cmpTakeTreeUnit` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cmpTextRow` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpTraj` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-charts.js` |  |
| `cmpTrajChart` | `/js/pages/compare-charts.js` | module-page | — |  |
| `cmpTreeBar` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `cmpVehicleList` | `/js/pages/compare-picker.js` | module-page | — |  |
| `cnLabel` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/ammo-editors.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `cnPart` | `/js/pages/armor.js` | module-page | — |  |
| `collectChanges` | `/js/legacy/06-collect.js` | legacy | `/js/legacy/03-app-main.js`、`/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `collectDarts` | `/js/pages/ammo.js` | module-page | — |  |
| `countermeasureHtml` | `/js/pages/air.js` | module-page | — |  |
| `countermeasuresHtml` | `/js/pages/air.js` | module-page | — |  |
| `crossCountryName` | `/js/pages/tech.js` | module-page | — |  |
| `crossKindName` | `/js/pages/tech.js` | module-page | — |  |
| `crossKindOf` | `/js/pages/tech.js` | module-page | — |  |
| `crossMetaLine` | `/js/pages/tech.js` | module-page | — |  |
| `crossNationDialog` | `/js/pages/backup.js` | module-page | — |  |
| `crossRemoveUnit` | `/js/pages/tech.js` | module-page | — |  |
| `crossUnitImg` | `/js/pages/tech.js` | module-page | — |  |
| `crossUnitMatches` | `/js/pages/tech.js` | module-page | — |  |
| `crossUnitsStripHtml` | `/js/pages/tech.js` | module-page | — |  |
| `cssq` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/legacy/03-app-main.js`、`/js/legacy/06-collect.js`、`/js/pages/air-hardpoints.js`、`/js/pages/ammo-create.js`、`/js/pages/armor.js`、`/js/pages/compare-picker.js`、`/js/pages/electronics.js`、`/js/shared-classic/ammo-utils.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `curKind` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `currentKind` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `customWeaponDialog` | `/js/pages/ammo-create.js` | module-page | — |  |
| `cwDel` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `cwRestoreLast` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `dartBlockHtml` | `/js/pages/ammo.js` | module-page | — |  |
| `dartLimits` | `/js/pages/ammo.js` | module-page | — |  |
| `dartMaterialCn` | `/js/pages/ammo.js` | module-page | — |  |
| `delCmpSel` | `/js/pages/compare-data.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `devicesHtml` | `/js/pages/electronics.js` | module-page | — |  |
| `dirtyCount` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/shared/dirty.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `dirtyDebounce` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `dirtyParts` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `dirtySeeded` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `discardDraft` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `duplicateDialog` | `/js/pages/backup.js` | module-page | — |  |
| `effParts` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `effPreviewHtml` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `electronicsHtml` | `/js/pages/electronics.js` | module-page | — |  |
| `enhanceNumInputs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `ensureCmpPool` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-picker.js` |  |
| `ensureCmpSlope` | `/js/pages/compare-data.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/compare-picker.js` |  |
| `enterCmpAmmoStep` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `eraArmorDecorDialog` | `/js/pages/air-dialogs.js` | module-page | — |  |
| `esc` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo-editors.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/backup.js`、`/js/pages/changelog.js`、`/js/pages/compare-3d.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-data.js`、`/js/pages/compare-hover.js`、`/js/pages/compare-picker.js`、`/js/pages/economy.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared-classic/armor-utils.js`、`/js/shared/damage-effects.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `explosiveStrength` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-charts.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `explosivesDialog` | `/js/pages/ammo-dialogs.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `findAmmoItem` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `flagCodeOfCountry` | `/js/pages/settings.js` | module-page | — |  |
| `flagGridHtml` | `/js/pages/settings.js` | module-page | — |  |
| `flushAmmoEdits` | `/js/pages/ammo-catalog.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/ammo.js` |  |
| `flushPendingEdits` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-engine.js`、`/js/pages/air.js`、`/js/pages/armor.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/ship.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `foldHints` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `groupTabs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `guidanceNeedTags` | `/js/pages/ammo.js` | module-page | — |  |
| `hardpointRow` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hardpointsHtml` | `/js/pages/air-hardpoints.js` | module-page | `/js/pages/air.js` |  |
| `hpAmmoCount` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpApplyView` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpBindView` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpBuildInfo` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpItemCardHtml` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpItemIcon` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpItemName` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpMatrixHtml` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpShow` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/mesh.js`、`/js/pages/power.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `hpSmooth` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `hpStore` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/06-collect.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `hpTierMeta` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `installDisabledReason` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `invalidateClientCaches` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `isNoisePart` | `/js/pages/armor.js` | module-page | — |  |
| `isPlaceholderUnit` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `isTtCollapsed` | `/js/pages/tech.js` | module-page | — |  |
| `kindOfArmorPart` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `kindOfSub` | `/js/shared-classic/armor-utils.js` | shared-classic | — | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `kindsFromLayersBuckets` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/mesh.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `layerTag` | `/js/pages/mesh.js` | module-page | — |  |
| `layoutCountry` | `/js/pages/tech.js` | module-page | — |  |
| `layoutFor` | `/js/pages/tech.js` | module-page | — |  |
| `loPenetration` | `/js/pages/ammo.js` | module-page | — |  |
| `loadAirThen` | `/js/pages/air.js` | module-page | — |  |
| `loadCrossUnits` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `loadExplosives` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-dialogs.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadFieldOptions` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadFlagList` | `/js/pages/settings.js` | module-page | — |  |
| `loadLayouts` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `loadMaterials` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadUnits` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/pages/backup.js`、`/js/pages/weight.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadWeaponNames` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `loadoutLimitHtml` | `/js/pages/air.js` | module-page | — |  |
| `matEqText` | `/js/pages/air.js` | module-page | — |  |
| `matSelect` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/armor.js`、`/js/pages/mesh.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `missileEditorHtml` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/pages/air-dialogs.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `modAmmoDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `mode` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/06-collect.js`、`/js/pages/air-engine.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-editors.js`、`/js/pages/compare-3d.js`、`/js/pages/compare-picker.js`、`/js/pages/settings.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared/damage-effects.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `mountVariantDialog` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `nestRackDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `newBeltDialog` | `/js/pages/ammo-dialogs.js` | module-page | — |  |
| `newBulletDialog` | `/js/pages/ammo-dialogs.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `newHardpointAmmoDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `newRackDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `nlbState` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `normalizeAmmoCatalog` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `num` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo-editors.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/compare-charts.js`、`/js/pages/compare-data.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/overview.js`、`/js/pages/power.js`、`/js/pages/ship.js`、`/js/pages/smoke.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `numDecimals` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `oldShipArmorHtml` | `/js/pages/ship.js` | module-page | — |  |
| `oldShipWeaponsHtml` | `/js/pages/ship.js` | module-page | — |  |
| `onSaveDraftResponse` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openAmmoCompare` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openAmmoDistributeDialog` | `/js/pages/ammo-create.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `openAmmoEditor` | `/js/pages/ammo-catalog.js` | module-page | — |  |
| `openCmpBig` | `/js/pages/compare-3d.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `openCrossManage` | `/js/pages/tech.js` | module-page | — |  |
| `openFactoryResetDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openGroupPopup` | `/js/pages/tech.js` | module-page | — |  |
| `openHistoryDialog` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openPendingPanel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `openSettingsDialog` | `/js/pages/settings.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `openUnit` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `optSelect` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `overheatDialog` | `/js/pages/power.js` | module-page | — |  |
| `part3dTag` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/air.js`、`/js/pages/armor.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `partWeight` | `/js/pages/armor.js` | module-page | `/js/shared-classic/armor-utils.js` |  |
| `payRow` | `/js/pages/air.js` | module-page | — |  |
| `payloadHtml` | `/js/pages/air.js` | module-page | — |  |
| `pendingGroups` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pendingRowHtml` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `phVisible` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pickCmpVehicle` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `placeholderCount` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `poll` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pollBody` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `pollTimer` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `post` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/backup.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/api.js`、`/js/shared/damage-effects.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `powerFieldsHtml` | `/js/pages/power.js` | module-page | — |  |
| `presetAddAmmoDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `prettyStem` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-create.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `propulsionHtml` | `/js/pages/ammo-editors.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `pushKinds` | `/js/pages/armor.js` | module-page | — |  |
| `qColor` | `/js/pages/mesh.js` | module-page | — |  |
| `rackDragEditorHtml` | `/js/pages/air-hardpoints.js` | module-page | — |  |
| `rackEditDialog` | `/js/pages/air-dialogs.js` | module-page | — |  |
| `rackSetAmmoDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `radarFieldsPanelHtml` | `/js/pages/electronics-radar.js` | module-page | — |  |
| `radarSimpleHtml` | `/js/pages/electronics.js` | module-page | `/js/pages/electronics-radar.js` |  |
| `rankLabel` | `/js/pages/tech.js` | module-page | — |  |
| `recalcSeg` | `/js/legacy/03-app-main.js` | legacy | `/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refetchData` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-engine.js`、`/js/pages/air.js`、`/js/pages/armor.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshAfterPendingChange` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshElectronicsRow` | `/js/pages/electronics.js` | module-page | — |  |
| `refreshModsPending` | `/js/legacy/06-collect.js` | legacy | `/js/pages/backup.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshOrigAfterSave` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `refreshRadarFieldsPanel` | `/js/pages/electronics-radar.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/electronics.js` |  |
| `reloadAirPayload` | `/js/pages/air.js` | module-page | `/js/pages/air-dialogs.js`、`/js/pages/air-hardpoints.js` |  |
| `reloadAmmo` | `/js/shared-classic/ammo-utils.js` | shared-classic | `/js/legacy/03-app-main.js`、`/js/pages/air-dialogs.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `reloadAmmoCatalog` | `/js/pages/ammo-catalog.js` | module-page | `/js/pages/ammo-create.js` |  |
| `renderAirAero` | `/js/pages/air.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAirArmor` | `/js/pages/air.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAirCm` | `/js/pages/air.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAirPayload` | `/js/pages/air.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAirPower` | `/js/pages/air.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/air-engine.js` |  |
| `renderAmmo` | `/js/pages/ammo.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAmmoCatalog` | `/js/pages/ammo-catalog.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderAmmoCompare` | `/js/pages/compare-picker.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderArmor` | `/js/pages/armor.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderBR` | `/js/pages/weight.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderChangelog` | `/js/pages/changelog.js` | module-page | — |  |
| `renderCmpAmmoPicker` | `/js/pages/compare-picker.js` | module-page | — |  |
| `renderCmpBody` | `/js/pages/compare-charts.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/compare-3d.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js` |  |
| `renderCmpCands` | `/js/pages/compare-data.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/compare-picker.js` |  |
| `renderCmpCountries` | `/js/pages/compare-picker.js` | module-page | — |  |
| `renderCmpPickPage` | `/js/pages/compare-picker.js` | module-page | — |  |
| `renderCmpSel` | `/js/pages/compare-data.js` | module-page | `/js/pages/compare-picker.js` |  |
| `renderCmpVList` | `/js/pages/compare-picker.js` | module-page | — |  |
| `renderCmpVehicles` | `/js/pages/compare-picker.js` | module-page | — |  |
| `renderEconomy` | `/js/pages/economy.js` | module-page | — |  |
| `renderElectronics` | `/js/pages/electronics.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderHardpointMap` | `/js/pages/air-hardpoints.js` | module-page | `/js/pages/air.js` |  |
| `renderMesh` | `/js/pages/mesh.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderOverview` | `/js/pages/overview.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderPendingPanel` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderPower` | `/js/pages/power.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderShipArmor` | `/js/pages/ship.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderShipWeapons` | `/js/pages/ship.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderSmoke` | `/js/pages/smoke.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `renderTab` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderTabGroups` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderTabs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `renderUnitList` | `/js/pages/tech.js` | module-page | — |  |
| `renderUnits` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js`、`/js/legacy/04-glossary-watermark.js` |  |
| `replaceAmmoDialog` | `/js/pages/air-dialogs.js` | module-page | `/js/pages/air-hardpoints.js` |  |
| `restoreDraft` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `restoreSensors` | `/js/pages/electronics.js` | module-page | — |  |
| `restoreVehicle` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `revertPendingAll` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `revertPendingOne` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `saveTreeFlag` | `/js/pages/settings.js` | module-page | — |  |
| `scheduleCmpBody` | `/js/pages/compare-charts.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/compare-3d.js` |  |
| `scheduleDirtySync` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `seekerDetailHtml` | `/js/pages/ammo-editors.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `seekerFieldsHtml` | `/js/pages/ammo-editors.js` | module-page | `/js/shared-classic/ammo-utils.js` |  |
| `setApplied` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setBtnBusy` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setHtml` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/ammo-create.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setMode` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setModsPending` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/06-collect.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setText` | `/js/legacy/03-app-main.js` | legacy | `/js/main.js`、`/js/pages/air-dialogs.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `setTtCollapsed` | `/js/pages/tech.js` | module-page | — |  |
| `setUnitView` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `setView` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js`、`/js/pages/tech.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `shipCn` | `/js/pages/ship.js` | module-page | — |  |
| `shipGroupRow` | `/js/pages/ship.js` | module-page | — |  |
| `shipGuard` | `/js/pages/ship.js` | module-page | — |  |
| `shipPartRow` | `/js/pages/ship.js` | module-page | — |  |
| `shipShellRowHtml` | `/js/pages/ship.js` | module-page | — |  |
| `shipWeaponsHtml` | `/js/pages/ship.js` | module-page | — |  |
| `shotFreqShort` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo.js`、`/js/pages/ship.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showChangelog` | `/js/pages/changelog.js` | module-page | — |  |
| `showDetail` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showNotReadyBanner` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showSaveError` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `showTree` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `skinMatHtml` | `/js/pages/air.js` | module-page | — |  |
| `so` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `sortParts` | `/js/shared-classic/armor-utils.js` | shared-classic | `/js/pages/armor.js`、`/js/pages/ship.js` | 二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除 |
| `stowageCardHtml` | `/js/pages/ammo.js` | module-page | — |  |
| `syncCmpDistUI` | `/js/pages/compare-charts.js` | module-page | — |  |
| `syncDirtyFromServer` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncDraftFromStatus` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncRail` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `syncV3Chips` | `/js/pages/mesh.js` | module-page | — |  |
| `tabGroup` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `tabGroupOf` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `tabsOfKind` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `techTreeCountryPicker` | `/js/pages/tech.js` | module-page | — |  |
| `techTreeHtml` | `/js/pages/tech.js` | module-page | — |  |
| `tipKey` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-editors.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `toast` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/legacy/06-collect.js`、`/js/main.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js`、`/js/pages/armor.js`、`/js/pages/backup.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js`、`/js/pages/mesh.js`、`/js/pages/power.js`、`/js/pages/settings.js`、`/js/pages/tech.js`、`/js/pages/weight.js`、`/js/shared-classic/ammo-utils.js`、`/js/shared/damage-effects.js`、`/js/shared/dom.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `toastUnitChange` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/ammo-catalog.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `torpedoReadonlyHtml` | `/js/pages/ammo-catalog.js` | module-page | `/js/pages/ammo.js` |  |
| `trText` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `treeFlagCode` | `/js/pages/settings.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `treeHtml` | `/js/pages/armor.js` | module-page | — |  |
| `ttColKey` | `/js/pages/tech.js` | module-page | — |  |
| `unitById` | `/js/pages/tech.js` | module-page | `/js/legacy/03-app-main.js` |  |
| `unitCardDialog` | `/js/pages/overview.js` | module-page | — |  |
| `unitIndex` | `/js/pages/tech.js` | module-page | — |  |
| `unitListHtml` | `/js/pages/tech.js` | module-page | — |  |
| `unitTag` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/ammo-create.js`、`/js/pages/compare-picker.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateCmpAngle` | `/js/pages/compare-data.js` | module-page | `/js/legacy/03-app-main.js`、`/js/pages/compare-3d.js` |  |
| `updateCrumbs` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateDirtyBadge` | `/js/legacy/03-app-main.js` | legacy | `/js/legacy/04-glossary-watermark.js`、`/js/legacy/06-collect.js`、`/js/pages/air-dialogs.js`、`/js/pages/air-engine.js`、`/js/pages/air-hardpoints.js`、`/js/pages/ammo-catalog.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js`、`/js/pages/electronics-radar.js`、`/js/pages/electronics.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `updateDraftUi` | `/js/legacy/03-app-main.js` | legacy | — | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `v3Legend` | `/js/pages/mesh.js` | module-page | — |  |
| `v3List` | `/js/pages/mesh.js` | module-page | — |  |
| `v3Panel` | `/js/pages/mesh.js` | module-page | — |  |
| `v3PushFilters` | `/js/pages/mesh.js` | module-page | — |  |
| `v3Select` | `/js/pages/mesh.js` | module-page | — |  |
| `v3Shell` | `/js/pages/mesh.js` | module-page | — |  |
| `viewErrorLog` | `/js/pages/settings.js` | module-page | — |  |
| `wait3D` | `/js/pages/mesh.js` | module-page | — |  |
| `warnMountWeight` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `wname` | `/js/legacy/03-app-main.js` | legacy | `/js/pages/air-dialogs.js`、`/js/pages/air-hardpoints.js`、`/js/pages/air.js`、`/js/pages/ammo-create.js`、`/js/pages/ammo-dialogs.js`、`/js/pages/ammo.js`、`/js/pages/compare-data.js`、`/js/pages/compare-picker.js`、`/js/pages/overview.js`、`/js/pages/ship.js`、`/js/shared-classic/ammo-utils.js` | 符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除 |
| `zoOpt` | `/js/pages/power.js` | module-page | — |  |

## 跨文件引用（已登记的「接口面」）

- `/js/legacy/03-app-main.js` → `/js/legacy/04-glossary-watermark.js`：`$`、`INTEGRITY_BROKEN`、`api`、`loadUnits`、`post`、`syncDirtyFromServer`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/legacy/05-syncbar-longapi.js`：`$`
- `/js/legacy/03-app-main.js` → `/js/legacy/06-collect.js`：`$`、`api`、`cmCalStore`、`hpStore`、`mode`、`setModsPending`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/main.js`：`$`、`api`、`dirtyCount`、`esc`、`num`、`post`、`setHtml`、`setText`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/air-dialogs.js`：`$`、`AMMO_CAT`、`AMMO_PICK_CATS`、`addApplied`、`api`、`changeFieldCount`、`closeDlg`、`cnLabel`、`esc`、`num`、`post`、`setHtml`、`setText`、`toast`、`toastUnitChange`、`updateDirtyBadge`、`warnMountWeight`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/air-engine.js`：`$`、`AE_RULES`、`AE_TIP`、`addApplied`、`closeDlg`、`esc`、`flushPendingEdits`、`mode`、`num`、`post`、`refetchData`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/pages/air-hardpoints.js`：`$`、`HP_INFO`、`HP_META`、`HP_VIEWS`、`addApplied`、`api`、`changeFieldCount`、`esc`、`num`、`post`、`toast`、`updateDirtyBadge`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/air.js`：`$`、`AIR_AERO_MODE`、`AIR_ARMOR_NOTE`、`AIR_LABEL`、`AIR_SIMPLE_PRESETS`、`AMMO_CAT`、`CM_TIPS`、`HAS_PART3D`、`PAY_TIP`、`RACK_LIB`、`_openSeq`、`addApplied`、`api`、`bumpDirtyNow`、`cmCalShow`、`esc`、`flushPendingEdits`、`num`、`post`、`refetchData`、`renderTab`、`so`、`toast`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo-catalog.js`：`$`、`AMMO_CAT`、`AMMO_PAGE`、`BOMB_FILTER`、`BOMB_FLAG_CN`、`FILTER`、`MOD_ONLY`、`RACK_LIB`、`UNITS`、`UNIT_CACHE`、`_ammoMore`、`_ammoScroll`、`addApplied`、`api`、`clearSaveError`、`closeDlg`、`esc`、`mode`、`num`、`openAmmoCompare`、`post`、`refreshOrigAfterSave`、`showSaveError`、`syncDirtyFromServer`、`toast`、`toastUnitChange`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo-create.js`：`$`、`AMMO_CAT`、`RACK_LIB`、`addApplied`、`api`、`closeDlg`、`esc`、`mode`、`num`、`post`、`prettyStem`、`setHtml`、`toast`、`unitTag`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo-dialogs.js`：`$`、`EXPLOSIVES`、`addApplied`、`closeDlg`、`esc`、`loadExplosives`、`num`、`post`、`toast`、`updateDirtyBadge`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo-editors.js`：`$`、`SEEKER_FLDS`、`cnLabel`、`esc`、`mode`、`num`、`tipKey`
- `/js/legacy/03-app-main.js` → `/js/pages/ammo.js`：`$`、`AMMO_SHOW_SHARED`、`BULLET_TYPES`、`DART_C`、`DART_LIMITS_DEF`、`DART_MATERIALS`、`_openSeq`、`addApplied`、`api`、`appliedChanges`、`beltNameCn`、`effPreviewHtml`、`esc`、`num`、`optSelect`、`post`、`shotFreqShort`、`toast`、`updateDirtyBadge`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/armor.js`：`$`、`ALERT_ARMOR`、`ARMOR_TIPS`、`BATCH_ERA`、`HAS_PART3D`、`HAS_TURRET_GROUP`、`KIND_NOTE`、`KIND_ORDER`、`KIND_SHORT`、`NOISE_PREFIXES`、`OPT`、`V3OPT`、`WANTPART`、`addApplied`、`api`、`closeDlg`、`esc`、`flushPendingEdits`、`matSelect`、`num`、`post`、`refetchData`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/backup.js`：`$`、`UNITS`、`api`、`esc`、`loadUnits`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/changelog.js`：`$`、`closeDlg`、`esc`
- `/js/legacy/03-app-main.js` → `/js/pages/compare-3d.js`：`$`、`CMP`、`CMP_BIG_KEY`、`CMP_DIST_CAP`、`CMP_YAW0`、`esc`、`mode`
- `/js/legacy/03-app-main.js` → `/js/pages/compare-charts.js`：`$`、`CMP`、`CMP_CHARTS`、`CMP_DIFF_ON`、`CMP_DIST_CAP`、`CMP_KLINE`、`CMP_LINEDIFFS`、`CMP_SLOPE`、`cmpRAF`、`esc`、`explosiveStrength`、`num`
- `/js/legacy/03-app-main.js` → `/js/pages/compare-data.js`：`$`、`AMMO_CAT`、`CMP`、`CMP_COLORS`、`CMP_COUNTRY_FULL`、`CMP_DIST_CAP`、`CMP_LIB`、`CMP_LIB_ERR`、`CMP_LIB_REASON`、`CMP_LIB_STALE`、`CMP_MAX`、`CMP_POOL`、`CMP_SLOPE`、`COUNTRY_ABBR`、`ammoEffect`、`api`、`esc`、`num`、`toast`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/compare-hover.js`：`CMP_CHARTS`、`CMP_KLINE`、`CMP_LINEDIFFS`、`esc`
- `/js/legacy/03-app-main.js` → `/js/pages/compare-picker.js`：`$`、`CMP`、`CMP_BRANCH_CN`、`CMP_COUNTRIES`、`CMP_KIND_CN`、`CMP_LIB`、`CMP_LIB_ERR`、`CMP_LIB_REASON`、`CMP_LIB_STALE`、`CMP_MAX`、`CMP_PICK_N`、`CMP_POOL`、`CMP_TREE_PICK`、`COUNTRY_CN`、`FILTER`、`LAYOUTS`、`MOD_ONLY`、`UNITS`、`api`、`bindAmmoCompare`、`bindAmmoCompareSteps`、`cmpBackToVehicleTree`、`esc`、`mode`、`setView`、`syncRail`、`toast`、`unitTag`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/economy.js`：`$`、`esc`
- `/js/legacy/03-app-main.js` → `/js/pages/electronics-radar.js`：`$`、`addApplied`、`api`、`esc`、`num`、`post`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/pages/electronics.js`：`$`、`RADAR_MODE`、`RADAR_SIMPLE_PRESETS`、`addApplied`、`api`、`bumpDirtyNow`、`currentKind`、`esc`、`flushPendingEdits`、`num`、`post`、`toast`、`updateDirtyBadge`
- `/js/legacy/03-app-main.js` → `/js/pages/mesh.js`：`$`、`ARMOR_TIPS`、`BATCH_ERA`、`BUCKET_CN`、`HP_FACTOR`、`KIND_SHORT`、`LAYER_CN`、`LAYER_LEGEND`、`V3`、`V3KEY`、`V3OPT`、`V3SEL`、`V3SHOWN`、`WANTPART`、`addApplied`、`api`、`esc`、`flushPendingEdits`、`hpShow`、`matSelect`、`num`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/overview.js`：`$`、`api`、`beltNameCn`、`esc`、`num`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/power.js`：`$`、`HP_FACTOR`、`addApplied`、`api`、`closeDlg`、`esc`、`hpShow`、`num`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/settings.js`：`$`、`API_DEBUG_ON`、`CMP_COUNTRIES`、`COUNTRY_CN`、`FILTER`、`FLAG_LIST`、`FLAG_MAIN_CODES`、`TREE_FLAG`、`TREE_FLAG_KEY`、`api`、`applyTreeFlagBg`、`closeDlg`、`esc`、`mode`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/ship.js`：`$`、`ARMOR_TIPS`、`OPT`、`esc`、`flushPendingEdits`、`num`、`shotFreqShort`、`wname`
- `/js/legacy/03-app-main.js` → `/js/pages/smoke.js`：`$`、`esc`、`num`
- `/js/legacy/03-app-main.js` → `/js/pages/tech.js`：`$`、`CMP_TREE_PICK`、`COUNTRY_CN`、`CROSS_UNITS`、`FILTER`、`KIND2TYPE`、`LAYOUTS`、`LAYOUTS_LOADING`、`ROMAN`、`SHOW_PLACEHOLDER`、`TREE_COL`、`UNITS`、`VIEW`、`_UMAP`、`_saveState`、`api`、`applyTreeFlagBg`、`closeDlg`、`cmpTakeTreeUnit`、`esc`、`flushPendingEdits`、`mode`、`num`、`openUnit`、`phVisible`、`placeholderCount`、`post`、`setMode`、`setView`、`toast`
- `/js/legacy/03-app-main.js` → `/js/pages/weight.js`：`$`、`BR_BYM_LABEL`、`esc`、`loadUnits`、`mode`、`num`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/shared-classic/ammo-utils.js`：`$`、`AMMO_SHOW_SHARED`、`ARMOR_TIPS`、`BULLET_TYPES`、`GUIDANCE_TARGETS`、`GUIDANCE_TYPE_CN`、`ROCKET_FLDS`、`api`、`beltNameCn`、`closeDlg`、`cnLabel`、`esc`、`num`、`optSelect`、`post`、`recalcSeg`、`renderTab`、`tipKey`、`toast`、`wname`
- `/js/legacy/03-app-main.js` → `/js/shared-classic/armor-utils.js`：`$`、`HAS_TURRET_GROUP`、`V3OPT`、`esc`
- `/js/legacy/03-app-main.js` → `/js/shared/api.js`：`api`、`post`
- `/js/legacy/03-app-main.js` → `/js/shared/damage-effects.js`：`$`、`esc`、`mode`、`post`、`toast`
- `/js/legacy/03-app-main.js` → `/js/shared/dirty.js`：`dirtyCount`
- `/js/legacy/03-app-main.js` → `/js/shared/dom.js`：`$`、`esc`、`num`、`setHtml`、`setText`、`toast`
- `/js/legacy/03-app-main.js` → `/js/shared/glossary.js`：`$`
- `/js/legacy/03-app-main.js` → `/js/shared/install-progress.js`：`$`
- `/js/legacy/06-collect.js` → `/js/legacy/03-app-main.js`：`collectChanges`
- `/js/legacy/06-collect.js` → `/js/pages/ammo-catalog.js`：`collectChanges`
- `/js/legacy/06-collect.js` → `/js/pages/backup.js`：`refreshModsPending`
- `/js/legacy/06-collect.js` → `/js/pages/tech.js`：`refreshModsPending`
- `/js/pages/air-dialogs.js` → `/js/pages/air-hardpoints.js`：`modAmmoDialog`、`nestRackDialog`、`newHardpointAmmoDialog`、`newRackDialog`、`presetAddAmmoDialog`、`rackSetAmmoDialog`、`replaceAmmoDialog`
- `/js/pages/air-engine.js` → `/js/legacy/06-collect.js`：`airEngineAdvCollect`
- `/js/pages/air-engine.js` → `/js/pages/air.js`：`airEngineHtml`、`bindAirEngineAdv`
- `/js/pages/air-hardpoints.js` → `/js/pages/air.js`：`bindHardpoints`、`hardpointsHtml`、`renderHardpointMap`
- `/js/pages/air.js` → `/js/legacy/03-app-main.js`：`renderAirAero`、`renderAirArmor`、`renderAirCm`、`renderAirPayload`、`renderAirPower`
- `/js/pages/air.js` → `/js/pages/air-dialogs.js`：`reloadAirPayload`
- `/js/pages/air.js` → `/js/pages/air-engine.js`：`renderAirPower`
- `/js/pages/air.js` → `/js/pages/air-hardpoints.js`：`reloadAirPayload`
- `/js/pages/ammo-catalog.js` → `/js/legacy/03-app-main.js`：`flushAmmoEdits`、`renderAmmoCatalog`
- `/js/pages/ammo-catalog.js` → `/js/pages/ammo-create.js`：`reloadAmmoCatalog`
- `/js/pages/ammo-catalog.js` → `/js/pages/ammo.js`：`flushAmmoEdits`、`torpedoReadonlyHtml`
- `/js/pages/ammo-create.js` → `/js/shared-classic/ammo-utils.js`：`addAmmoDialog`、`openAmmoDistributeDialog`
- `/js/pages/ammo-dialogs.js` → `/js/shared-classic/ammo-utils.js`：`explosivesDialog`、`newBulletDialog`
- `/js/pages/ammo-editors.js` → `/js/shared-classic/ammo-utils.js`：`propulsionHtml`、`seekerDetailHtml`、`seekerFieldsHtml`
- `/js/pages/ammo.js` → `/js/legacy/03-app-main.js`：`renderAmmo`
- `/js/pages/ammo.js` → `/js/shared-classic/ammo-utils.js`：`ammoBeltStats`、`ammoUnlockToggle`
- `/js/pages/armor.js` → `/js/legacy/03-app-main.js`：`renderArmor`
- `/js/pages/armor.js` → `/js/shared-classic/armor-utils.js`：`partWeight`
- `/js/pages/changelog.js` → `/js/legacy/03-app-main.js`：`clDetailClose`、`clDetailOpen_`
- `/js/pages/compare-3d.js` → `/js/legacy/03-app-main.js`：`openCmpBig`
- `/js/pages/compare-3d.js` → `/js/pages/compare-charts.js`：`bindCmp3dHover`、`cmpSurfSection`
- `/js/pages/compare-charts.js` → `/js/legacy/03-app-main.js`：`renderCmpBody`、`scheduleCmpBody`
- `/js/pages/compare-charts.js` → `/js/pages/compare-3d.js`：`renderCmpBody`、`scheduleCmpBody`
- `/js/pages/compare-charts.js` → `/js/pages/compare-data.js`：`renderCmpBody`
- `/js/pages/compare-charts.js` → `/js/pages/compare-picker.js`：`cmpAngleBar`、`cmpDistBar`、`renderCmpBody`
- `/js/pages/compare-data.js` → `/js/legacy/03-app-main.js`：`addCmpSel`、`delCmpSel`、`ensureCmpSlope`、`renderCmpCands`、`updateCmpAngle`
- `/js/pages/compare-data.js` → `/js/pages/compare-3d.js`：`cmp3dAttrs`、`cmp3dGeom`、`cmpCoefAt`、`cmpHeatmap`、`cmpN`、`cmpNum`、`cmpPen`、`cmpPenAt`、`cmpSeriesColor`、`cmpSurfCtx`、`updateCmpAngle`
- `/js/pages/compare-data.js` → `/js/pages/compare-charts.js`：`cmpCoefAt`、`cmpDistMax`、`cmpHitpoints`、`cmpN`、`cmpNiceMax`、`cmpNum`、`cmpNumRow`、`cmpPen`、`cmpPenAt`、`cmpRowHtml`、`cmpSeriesColor`、`cmpSlopeModel`、`cmpSlopePreset`、`cmpTextRow`、`cmpTraj`
- `/js/pages/compare-data.js` → `/js/pages/compare-hover.js`：`cmpN`、`cmpNiceMax`、`cmpNum`、`cmpPenAt`
- `/js/pages/compare-data.js` → `/js/pages/compare-picker.js`：`cmpCandList`、`cmpCountryOfBelt`、`cmpN`、`cmpNum`、`ensureCmpPool`、`ensureCmpSlope`、`renderCmpCands`、`renderCmpSel`
- `/js/pages/compare-hover.js` → `/js/pages/compare-charts.js`：`bindCmpChartHover`、`bindCmpKlineDiffHover`、`bindCmpKlineHover`、`bindCmpLineDiffHover`
- `/js/pages/compare-picker.js` → `/js/legacy/03-app-main.js`：`cmpFocusTreeUnit`、`cmpPrepareTreePick`、`cmpTreeBar`、`enterCmpAmmoStep`、`pickCmpVehicle`、`renderAmmoCompare`
- `/js/pages/electronics-radar.js` → `/js/legacy/03-app-main.js`：`refreshRadarFieldsPanel`
- `/js/pages/electronics-radar.js` → `/js/pages/electronics.js`：`avionicsHtml`、`bindRadarFieldsPanel`、`refreshRadarFieldsPanel`
- `/js/pages/electronics.js` → `/js/legacy/03-app-main.js`：`renderElectronics`
- `/js/pages/electronics.js` → `/js/pages/electronics-radar.js`：`bindRadarSimple`、`radarSimpleHtml`
- `/js/pages/mesh.js` → `/js/legacy/03-app-main.js`：`renderMesh`
- `/js/pages/overview.js` → `/js/legacy/03-app-main.js`：`renderOverview`
- `/js/pages/power.js` → `/js/legacy/03-app-main.js`：`renderPower`
- `/js/pages/settings.js` → `/js/legacy/03-app-main.js`：`openSettingsDialog`、`treeFlagCode`
- `/js/pages/ship.js` → `/js/legacy/03-app-main.js`：`renderShipArmor`、`renderShipWeapons`
- `/js/pages/smoke.js` → `/js/legacy/03-app-main.js`：`renderSmoke`
- `/js/pages/tech.js` → `/js/legacy/03-app-main.js`：`applyViewUI`、`buildFilters`、`loadCrossUnits`、`loadLayouts`、`renderUnits`、`setUnitView`、`unitById`
- `/js/pages/tech.js` → `/js/legacy/04-glossary-watermark.js`：`buildFilters`、`renderUnits`
- `/js/pages/weight.js` → `/js/legacy/03-app-main.js`：`renderBR`
- `/js/shared-classic/ammo-utils.js` → `/js/legacy/03-app-main.js`：`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/air-dialogs.js`：`ammoPickCat`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/air.js`：`bindAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/ammo-catalog.js`：`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/ammo-create.js`：`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/ammo-dialogs.js`：`reloadAmmo`
- `/js/shared-classic/ammo-utils.js` → `/js/pages/ammo.js`：`bindAmmo`、`bombEditorHtml`、`missileEditorHtml`、`reloadAmmo`
- `/js/shared-classic/armor-utils.js` → `/js/legacy/03-app-main.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/legacy/06-collect.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/air-hardpoints.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/air.js`：`bindAirInputs`、`part3dTag`
- `/js/shared-classic/armor-utils.js` → `/js/pages/ammo-create.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/armor.js`：`armorEff`、`bindAirInputs`、`cssq`、`kindOfArmorPart`、`part3dTag`、`sortParts`
- `/js/shared-classic/armor-utils.js` → `/js/pages/compare-picker.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/electronics.js`：`cssq`
- `/js/shared-classic/armor-utils.js` → `/js/pages/mesh.js`：`armorEff`、`kindsFromLayersBuckets`
- `/js/shared-classic/armor-utils.js` → `/js/pages/ship.js`：`sortParts`
- `/js/shared-classic/armor-utils.js` → `/js/shared-classic/ammo-utils.js`：`cssq`

## inline 事件处理器（模板里的 onclick 等，必须是已定义的全局名）

- `aeroModeSet`（出现在 `/js/pages/ammo-editors.js`）
- `airAutoTune`（出现在 `/js/pages/air-engine.js`）
- `airAutoTw`（出现在 `/js/pages/air-engine.js`）
- `applyAirEngineAdv`（出现在 `/js/pages/air-engine.js`）
- `closeCmpBig`（出现在 `/index.html`）
- `cmpBigRotate`（出现在 `/index.html`）
- `customWeaponDialog`（出现在 `/js/pages/air-dialogs.js`）
- `customWeaponDialog`（出现在 `/js/pages/air-hardpoints.js`）
- `customWeaponDialog`（出现在 `/js/pages/ammo-catalog.js`）
- `customWeaponDialog`（出现在 `/js/pages/ammo.js`）
- `cwRestoreLast`（出现在 `/js/pages/ammo-catalog.js`）
- `eraArmorDecorDialog`（出现在 `/js/pages/air-hardpoints.js`）
- `if`（出现在 `/index.html`）
- `newBeltDialog`（出现在 `/js/pages/ammo.js`）
- `openAmmoDistributeDialog`（出现在 `/js/pages/ammo.js`）
- `rackEditDialog`（出现在 `/js/pages/air-hardpoints.js`）
- `rackEditDialog`（出现在 `/js/pages/ammo-catalog.js`）
- `restoreSensors`（出现在 `/js/pages/electronics.js`）
- `unitCardDialog`（出现在 `/js/pages/overview.js`）

## window shim（过渡期全局出口）

- `window.SYNC_LONG_APIS`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__WT3D_STRUCT_MODE`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.__WT3D_STRUCT_ON`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.__WTSHARED`（定义于 `/js/main.js`，提供者 module：`/js/main.js`）
- `window.__WTV`（定义于 `/js/legacy/01-boot-version-errbar.js`）
- `window.__armorLimit`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.__bootT0`（定义于 `/js/legacy/03-app-main.js`）
- `window.__cacheEpoch`（定义于 `/js/legacy/03-app-main.js`）
- `window.__cacheEpochWhy`（定义于 `/js/legacy/03-app-main.js`）
- `window.__draftConflict`（定义于 `/js/legacy/03-app-main.js`）
- `window.__draftInfo`（定义于 `/js/legacy/03-app-main.js`）
- `window.__draftVersion`（定义于 `/js/legacy/03-app-main.js`）
- `window.__glossaryInit`（定义于 `/js/shared/glossary.js`，提供者 module：`/js/shared/glossary.js`）
- `window.__glossaryOpen`（定义于 `/js/shared/glossary.js`，提供者 module：`/js/shared/glossary.js`）
- `window.__installProgress`（定义于 `/js/shared/install-progress.js`，提供者 module：`/js/shared/install-progress.js`）
- `window.__installProgressClose`（定义于 `/js/shared/install-progress.js`，提供者 module：`/js/shared/install-progress.js`）
- `window.__installProgressOpen`（定义于 `/js/shared/install-progress.js`，提供者 module：`/js/shared/install-progress.js`）
- `window.__installRunJob`（定义于 `/js/legacy/03-app-main.js`）
- `window.__installShowError`（定义于 `/js/legacy/03-app-main.js`）
- `window.__lastBtn`（定义于 `/js/legacy/03-app-main.js`）
- `window.__verDriftShown`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wlHideHelp`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wlShowHelp`（定义于 `/js/legacy/03-app-main.js`）
- `window.__wtSyncGet`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncHide`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncPaint`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.__wtSyncShow`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window._aeRead`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window._ammoMoreClick`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window._hpChip`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window._hpDelBtn`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window._metaDone`（定义于 `/js/legacy/03-app-main.js`）
- `window._status`（定义于 `/js/legacy/03-app-main.js`）
- `window.addAmmoDialog`（定义于 `/js/pages/ammo-create.js`，提供者 module：`/js/pages/ammo-create.js`）
- `window.addCmpSel`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.addVariantDialog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.aeroModeSet`（定义于 `/js/pages/ammo-editors.js`，提供者 module：`/js/pages/ammo-editors.js`）
- `window.airAeroDialectHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airAeroHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airAeroRow`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airAutoTune`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airAutoTw`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airCn`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airEngineAdvCollect`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airEngineAdvHints`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airEngineAdvHtml`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airEngineHtml`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.airFuelHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airGroupsHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airHeadHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airPerfHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airSimpleHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.airSkinPartsHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.ammoBeltShared`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.ammoBeltStats`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.ammoBeltUsable`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.ammoGridHtml`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.ammoGunHasModTree`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.ammoItemBody`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.ammoItemHtml`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.ammoUnlockToggle`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.ammoVariantHtml`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.ammoWeaponCards`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.api`（定义于 `/js/shared/api.js`，提供者 module：`/js/shared/api.js`）
- `window.apiSync`（定义于 `/js/legacy/05-syncbar-longapi.js`）
- `window.applyAirEngineAdv`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.applyViewUI`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.apsHtml`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.armorGroupRow`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.armorPartRow`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.avionicsHtml`（定义于 `/js/pages/electronics-radar.js`，提供者 module：`/js/pages/electronics-radar.js`）
- `window.batchDialog`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.beltHtml`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.bindAirEngineAdv`（定义于 `/js/pages/air-engine.js`，提供者 module：`/js/pages/air-engine.js`）
- `window.bindAirPerf`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.bindAirSimple`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.bindAmmoCatalog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.bindCmp3dHover`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.bindCmpChartHover`（定义于 `/js/pages/compare-hover.js`，提供者 module：`/js/pages/compare-hover.js`）
- `window.bindCmpKlineDiffHover`（定义于 `/js/pages/compare-hover.js`，提供者 module：`/js/pages/compare-hover.js`）
- `window.bindCmpKlineHover`（定义于 `/js/pages/compare-hover.js`，提供者 module：`/js/pages/compare-hover.js`）
- `window.bindCmpLineDiffHover`（定义于 `/js/pages/compare-hover.js`，提供者 module：`/js/pages/compare-hover.js`）
- `window.bindCrossStrip`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.bindDarts`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.bindHardpoints`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.bindLoadoutLimit`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.bindRadarFieldsPanel`（定义于 `/js/pages/electronics-radar.js`，提供者 module：`/js/pages/electronics-radar.js`）
- `window.bindRadarSimple`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.bindShipInputs`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.bindTreeClicks`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.bindV3PanelInputs`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.bindV3Shell`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.bindVehicleControls`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.bombFlagTags`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.brBaseTitle`（定义于 `/js/pages/weight.js`，提供者 module：`/js/pages/weight.js`）
- `window.brHtml`（定义于 `/js/pages/weight.js`，提供者 module：`/js/pages/weight.js`）
- `window.buildFilters`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.bulletEditorHtml`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.clDetailClose`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clDetailOpen`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clDetailOpen_`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clGoPage`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clI18nArr`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clI18nText`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clLang`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clPageBody`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.clPageDetail`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.closeCmpBig`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.closeDlg`（定义于 `/js/shared/install-progress.js`，提供者 module：`/js/shared/install-progress.js`）
- `window.cmKindOf`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.cmp3dAttrs`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmp3dGeom`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpAngChart`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpAngleBar`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpBest`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpBigRotate`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.cmpCandList`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpChartCard`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpCoefAt`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpCountryCardHtml`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpCountryCounts`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpCountryOfBelt`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpCountrySectionHtml`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpCountryUnits`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpDistBar`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpDistChart`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpDistMax`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpFirstNum`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpFocusTreeUnit`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpGroupHasUnit`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpHeatColor`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpHeatText`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpHeatmap`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpHitpoints`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpIcon`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpKlineBody`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpKlineDiffHtml`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpKlineSection`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpLegendHtml`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpLineDiffHtml`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpLineSvg`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpLoadUnitAmmoFilter`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpMaxDistOf`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpN`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpNiceMax`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpNormSection`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpNormalize`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpNum`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpNumRow`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpOpenAmmoLibrary`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpPen`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpPenAt`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpPickVehicles`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpPrepareTreePick`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpRowHtml`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSeriesColor`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSlopeGroups`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSlopeM`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSlopeModel`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSlopePreset`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSurfCtx`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpSurfSection`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.cmpSurface3d`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.cmpSurface3dOverlay`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.cmpSurfaceBars`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.cmpTextRow`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpTraj`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.cmpTrajChart`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.cmpTreeBar`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cmpVehicleList`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.cnPart`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.collectDarts`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.confirm`（定义于 `/js/legacy/03-app-main.js`）
- `window.countermeasureHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.countermeasuresHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.crossCountryName`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossKindName`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossKindOf`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossMetaLine`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossNationDialog`（定义于 `/js/pages/backup.js`，提供者 module：`/js/pages/backup.js`）
- `window.crossRemoveUnit`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossUnitImg`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossUnitMatches`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.crossUnitsStripHtml`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.customWeaponDialog`（定义于 `/js/pages/ammo-create.js`，提供者 module：`/js/pages/ammo-create.js`）
- `window.cwDel`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.cwRestoreLast`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.dartBlockHtml`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.dartLimits`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.dartMaterialCn`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.delCmpSel`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.devicesHtml`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.dirtyCount`（定义于 `/js/shared/dirty.js`，提供者 module：`/js/shared/dirty.js`）
- `window.duplicateDialog`（定义于 `/js/pages/backup.js`，提供者 module：`/js/pages/backup.js`）
- `window.electronicsHtml`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.ensureCmpPool`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.ensureCmpSlope`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.enterCmpAmmoStep`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.eraArmorDecorDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.explosivesDialog`（定义于 `/js/pages/ammo-dialogs.js`，提供者 module：`/js/pages/ammo-dialogs.js`）
- `window.findAmmoItem`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.flagCodeOfCountry`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.flagGridHtml`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.flushAmmoEdits`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.guidanceNeedTags`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.hardpointRow`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hardpointsHtml`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpAmmoCount`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpApplyView`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpBindView`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpBuildInfo`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpItemCardHtml`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpItemIcon`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpItemName`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpMatrixExpHtml`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpMatrixHtml`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpSmooth`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.hpTierMeta`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.installDisabledReason`（定义于 `/js/shared/dirty.js`，提供者 module：`/js/shared/dirty.js`）
- `window.isNoisePart`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.isTtCollapsed`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.layerTag`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.layoutCountry`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.layoutFor`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.loPenetration`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.loadAirThen`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.loadCrossUnits`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.loadFlagList`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.loadLayouts`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.loadoutLimitHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.matEqText`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.modAmmoDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.mountVariantDialog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.nestRackDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.newBeltDialog`（定义于 `/js/pages/ammo-dialogs.js`，提供者 module：`/js/pages/ammo-dialogs.js`）
- `window.newBulletDialog`（定义于 `/js/pages/ammo-dialogs.js`，提供者 module：`/js/pages/ammo-dialogs.js`）
- `window.newHardpointAmmoDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.newRackDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.normalizeAmmoCatalog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.oldShipArmorHtml`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.oldShipWeaponsHtml`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.openAmmoDistributeDialog`（定义于 `/js/pages/ammo-create.js`，提供者 module：`/js/pages/ammo-create.js`）
- `window.openAmmoEditor`（定义于 `/js/legacy/03-app-main.js`）
- `window.openCmpBig`（定义于 `/js/pages/compare-3d.js`，提供者 module：`/js/pages/compare-3d.js`）
- `window.openCrossManage`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.openGroupPopup`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.openSettingsDialog`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.overheatDialog`（定义于 `/js/pages/power.js`，提供者 module：`/js/pages/power.js`）
- `window.partWeight`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.payRow`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.payloadHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.pickCmpVehicle`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.powerFieldsHtml`（定义于 `/js/pages/power.js`，提供者 module：`/js/pages/power.js`）
- `window.presetAddAmmoDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.propulsionHtml`（定义于 `/js/pages/ammo-editors.js`，提供者 module：`/js/pages/ammo-editors.js`）
- `window.pushKinds`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.qColor`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.rackDragEditorHtml`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.rackEditDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.rackSetAmmoDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.radarFieldsPanelHtml`（定义于 `/js/pages/electronics-radar.js`，提供者 module：`/js/pages/electronics-radar.js`）
- `window.radarSimpleHtml`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.rankLabel`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.refreshElectronicsRow`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.refreshRadarFieldsPanel`（定义于 `/js/pages/electronics-radar.js`，提供者 module：`/js/pages/electronics-radar.js`）
- `window.reloadAirPayload`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.reloadAmmoCatalog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.renderAirAero`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.renderAirArmor`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.renderAirCm`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.renderAirPayload`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.renderAirPower`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.renderAmmo`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.renderAmmoCatalog`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.renderAmmoCompare`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderArmor`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.renderBR`（定义于 `/js/pages/weight.js`，提供者 module：`/js/pages/weight.js`）
- `window.renderChangelog`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.renderCmpAmmoPicker`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderCmpBody`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.renderCmpCands`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.renderCmpCountries`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderCmpPickPage`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderCmpSel`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.renderCmpVList`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderCmpVehicles`（定义于 `/js/pages/compare-picker.js`，提供者 module：`/js/pages/compare-picker.js`）
- `window.renderEconomy`（定义于 `/js/pages/economy.js`，提供者 module：`/js/pages/economy.js`）
- `window.renderElectronics`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.renderHardpointMap`（定义于 `/js/pages/air-hardpoints.js`，提供者 module：`/js/pages/air-hardpoints.js`）
- `window.renderMesh`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.renderOverview`（定义于 `/js/pages/overview.js`，提供者 module：`/js/pages/overview.js`）
- `window.renderPower`（定义于 `/js/pages/power.js`，提供者 module：`/js/pages/power.js`）
- `window.renderShipArmor`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.renderShipWeapons`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.renderSmoke`（定义于 `/js/pages/smoke.js`，提供者 module：`/js/pages/smoke.js`）
- `window.renderUnitList`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.renderUnits`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.replaceAmmoDialog`（定义于 `/js/pages/air-dialogs.js`，提供者 module：`/js/pages/air-dialogs.js`）
- `window.restoreSensors`（定义于 `/js/pages/electronics.js`，提供者 module：`/js/pages/electronics.js`）
- `window.saveTreeFlag`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.scheduleCmpBody`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.seekerDetailHtml`（定义于 `/js/pages/ammo-editors.js`，提供者 module：`/js/pages/ammo-editors.js`）
- `window.seekerFieldsHtml`（定义于 `/js/pages/ammo-editors.js`，提供者 module：`/js/pages/ammo-editors.js`）
- `window.setTtCollapsed`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.setUnitView`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.shipCn`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.shipGroupRow`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.shipGuard`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.shipPartRow`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.shipShellRowHtml`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.shipWeaponsHtml`（定义于 `/js/pages/ship.js`，提供者 module：`/js/pages/ship.js`）
- `window.showChangelog`（定义于 `/js/pages/changelog.js`，提供者 module：`/js/pages/changelog.js`）
- `window.skinMatHtml`（定义于 `/js/pages/air.js`，提供者 module：`/js/pages/air.js`）
- `window.stowageCardHtml`（定义于 `/js/pages/ammo.js`，提供者 module：`/js/pages/ammo.js`）
- `window.syncCmpDistUI`（定义于 `/js/pages/compare-charts.js`，提供者 module：`/js/pages/compare-charts.js`）
- `window.syncV3Chips`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.techTreeCountryPicker`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.techTreeHtml`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.toast`（定义于 `/js/shared/dom.js`，提供者 module：`/js/shared/dom.js`）
- `window.torpedoReadonlyHtml`（定义于 `/js/pages/ammo-catalog.js`，提供者 module：`/js/pages/ammo-catalog.js`）
- `window.treeFlagCode`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.treeHtml`（定义于 `/js/pages/armor.js`，提供者 module：`/js/pages/armor.js`）
- `window.ttColKey`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.uiConfirm`（定义于 `/js/legacy/03-app-main.js`）
- `window.unitById`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.unitCardDialog`（定义于 `/js/pages/overview.js`，提供者 module：`/js/pages/overview.js`）
- `window.unitIndex`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.unitListHtml`（定义于 `/js/pages/tech.js`，提供者 module：`/js/pages/tech.js`）
- `window.updateCmpAngle`（定义于 `/js/pages/compare-data.js`，提供者 module：`/js/pages/compare-data.js`）
- `window.updateDirtyBadge`（定义于 `/js/shared/dirty.js`，提供者 module：`/js/shared/dirty.js`）
- `window.v3Legend`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.v3List`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.v3Panel`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.v3PushFilters`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.v3Select`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.v3Shell`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.viewErrorLog`（定义于 `/js/pages/settings.js`，提供者 module：`/js/pages/settings.js`）
- `window.wait3D`（定义于 `/js/pages/mesh.js`，提供者 module：`/js/pages/mesh.js`）
- `window.zoOpt`（定义于 `/js/pages/power.js`，提供者 module：`/js/pages/power.js`）
