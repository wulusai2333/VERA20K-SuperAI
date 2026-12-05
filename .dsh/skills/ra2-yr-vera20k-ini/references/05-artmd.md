# 05 · artmd

## 覆盖范围

`artmd.ini` 的表现层：每个 sprite 节描述一个对象/动画/弹体的外观、图标、动画槽位、
炮塔与开火坐标、影子与绘制顺序。字段行只收 `data/reports/field-catalog.json` 里
`kind=field` 且 `retail.files` 含 `artmd.ini` 的键（333 个）；数字键（`kind=registry_index`）
不进入字段表。

本页字段行由 catalog 过滤得到，列与标记规则同 `02-global-sections.md`；catalog 更新后以
catalog 为准。artmd 没有 `engine_only` 键，所以「扩展」列恒为 `—`。

## rules 与 art 的分工

- **rulesmd 定义逻辑，artmd 定义表现。** 零售 artmd 头注释写明：每个 sprite 节名由
  RULES.INI 按名引用（`artmd.ini:5-7`）。rules 里的 TechnoType 节名与 artmd 的 Art 节名
  对齐；`Image=` 可以把对象改挂到别的 Art 节（`artmd.ini:122`）。
- artmd 管：图标（`Cameo`/`AltCameo`，`artmd.ini:113-114`）、步兵序列（`Sequence`，
  `artmd.ini:115`）、体素标记（`Voxel`，`artmd.ini:606`）、炮塔偏移与炮口坐标
  （`TurretOffset`/`PBarrelLength`/`PrimaryFireFLH`）、动画槽位（`ActiveAnim*` 等）、
  影子与绘制顺序（`Shadow`/`ZAdjust`/`YSortAdjust`）。
- rulesmd 管：造价、生命、武器、建造前提、装甲等逻辑值。同名键按所在节
  解释，不能只看键名。
- **两个常见误解**：`TurretAnim` 不在 artmd——零售只把它写在 rulesmd
  （`rulesmd.ini:12122`，`[NASAM]`）；`BarrelAnim` 在 catalog 与 29 个零售 INI 中都不存在，
  不要凭记忆补。artmd 里与炮管相关的是 `PBarrelLength`（`artmd.ini:611`）与
  `PBarrelThickness`（`artmd.ini:4926`）。

## 图例（来源分级）

| 标记 | 含义 | 用途 |
| --- | --- | --- |
| `R` | 官方零售 INI 样本 | 唯一的值权威 |
| `E` | VERA20K 实现读取点 | 判断引擎是否读，不证明原版 |
| `M` | ModEnc 社区解释 | 只解释语义/默认值 |
| `F` | FA2 第三方文本 | 只作线索，不作权威 |
| `C` | R 与 E 交叉核对 | 发现差异，不是来源 |
| `R+?` | 有 R、无 M 的展示标记 | 不编造解释或默认值 |

列含义：`类型/读取器` 来自 VERA20K `.read_*` 扫描（`—` 表示本快照扫描不到，不等于原版不读）；`官方零售样本` 是该键在零售文件里的 `file:line` 与值；`ModEnc 默认/解释` 只解释语义，不是零售值；`扩展` 只对 `engine_only` 键显示 `ares`/`phobos`/`engine_unclassified`；`标记` 见上表。

## Art 字段表

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `ActiveAnim` | — | `artmd.ini:1158` = GATECH_A | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimDamaged` | — | `artmd.ini:1159` = GATECH_AD | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimFour` | — | `artmd.ini:1736` = NAREFNL4 | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimFourDamaged` | — | `artmd.ini:1738` = NAREFNL4D | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimFourYSort` | — | `artmd.ini:1786` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimFourZAdjust` | — | `artmd.ini:1737` = -5 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimGarrisoned` | — | `artmd.ini:8978` = CAWA19_AG | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimPowered` | — | `artmd.ini:3159` = yes | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimPoweredLight` | — | `artmd.ini:4457` = yes | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimPoweredSpecial` | — | `artmd.ini:3225` = true | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimThree` | — | `artmd.ini:1733` = NAREFNL3 | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimThreeDamaged` | — | `artmd.ini:1735` = NAREFNL3D | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimThreePowered` | — | `artmd.ini:2704` = no | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimThreePoweredLight` | — | `artmd.ini:3168` = yes | 默认 `no`；BuildingTypes | — | R+M |
| `ActiveAnimThreeYSort` | — | `artmd.ini:1783` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimThreeZAdjust` | — | `artmd.ini:1734` = -5 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimTwo` | — | `artmd.ini:1236` = GAWEAP_B | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimTwoDamaged` | — | `artmd.ini:1237` = GAWEAP_BD | 默认 `none`；BuildingTypes | — | R+M |
| `ActiveAnimTwoPowered` | — | `artmd.ini:3163` = no | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimTwoPoweredLight` | — | `artmd.ini:3164` = yes | 默认 `yes`；BuildingTypes | — | R+M |
| `ActiveAnimTwoYSort` | — | `artmd.ini:1780` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimTwoZAdjust` | — | `artmd.ini:1241` = -70 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimY` | — | `artmd.ini:2028` = -12 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimYSort` | — | `artmd.ini:1229` = 10 | 默认 `0`；BuildingTypes | — | R+M |
| `ActiveAnimZAdjust` | — | `artmd.ini:1160` = -120 | 默认 `0`；BuildingTypes | — | R+M |
| `AddOccupy` | — | `artmd.ini:8685` = -1,2 | — | — | R+? |
| `AddOccupy1` | — | `artmd.ini:1188` = -3,-2 | — | — | R+? |
| `AddOccupy2` | — | `artmd.ini:1189` = -3,-3 | — | — | R+? |
| `AddOccupy3` | — | `artmd.ini:1190` = -4,-4 | — | — | R+? |
| `AddOccupy4` | — | `artmd.ini:1191` = -2,-3 | — | — | R+? |
| `AddOccupy5` | — | `artmd.ini:2729` = -4,-2 | — | — | R+? |
| `AddOccupy6` | — | `artmd.ini:2730` = -4,-3 | — | — | R+? |
| `AddOccupy7` | — | `artmd.ini:8476` = -3,0 | — | — | R+? |
| `AddOccupy8` | — | `artmd.ini:8477` = -4,-1 | — | — | R+? |
| `AirDeathFalling` | — | `artmd.ini:14581` = 348,1,0 | — | — | R+? |
| `AirDeathFinish` | — | `artmd.ini:14582` = 349,6,0 | — | — | R+? |
| `AirDeathStart` | — | `artmd.ini:14580` = 340,8,0 | — | — | R+? |
| `AltCameo` | read_name | `artmd.ini:114` = JJETUICO | 默认 `XXICON`；Technoes | — | R+E+M |
| `AlternateFLH0` | — | `artmd.ini:642` = 0,25,90 | — | — | R+? |
| `AlternateFLH1` | — | `artmd.ini:643` = 0,-25,90 | — | — | R+? |
| `AlternateFLH2` | — | `artmd.ini:644` = -50,25,90 | — | — | R+? |
| `AlternateFLH3` | — | `artmd.ini:645` = -50,-25,90 | — | — | R+? |
| `AlternateFLH4` | — | `artmd.ini:646` = -25,0,90 | — | — | R+? |
| `AltPalette` | read_bool | `artmd.ini:4543` = yes | 默认 `no`；Animations | — | R+E+M |
| `AnimActive` | — | `artmd.ini:1220` = 0,1,0 | 默认 `0,0,0`；BuildingTypes | — | R+M |
| `AnimHigh` | read_int | `artmd.ini:19222` = 14 | 默认 `0`；Projectiles | — | R+E+M |
| `AnimLow` | read_int | `artmd.ini:19221` = 0 | 默认 `0`；Projectiles | — | R+E+M |
| `AnimPalette` | read_bool | `artmd.ini:14811` = yes | 默认 `no`；Projectiles | — | R+E+M |
| `AnimRate` | read_int | `artmd.ini:19261` = 1 | 默认 `0`；Projectiles | — | R+E+M |
| `BibShape` | read_name | `artmd.ini:1235` = GAWEAPBB | 默认 `None`；BuildingTypes | — | R+E+M |
| `Bouncer` | read_bool | `artmd.ini:14999` = yes | 默认 `no`；Animations | — | R+E+M |
| `Buildup` | read_string | `artmd.ini:1154` = GATECHMK | 默认 `none`；BuildingTypes | — | R+E+M |
| `Cameo` | read_name | `artmd.ini:113` = JJETICON | 默认 `XXICON`；InfantryTypes/VehicleTypes/Aircra... | — | R+E+M |
| `CanBeHidden` | read_bool | `artmd.ini:731` = no | 默认 `yes`；AircraftTypes/BuildingTypes/Infantry... | — | R+E+M |
| `CanHideThings` | read_bool | `artmd.ini:1161` = True | — | — | R+E+? |
| `Carry` | — | `artmd.ini:13849` = 228,6,6 | 默认 `0,0,0 (Sequence)`；Sequence | — | R+M |
| `ChargeAnim` | — | `artmd.ini:4431` = yes | 默认 `none`；BuildingTypes | — | R+M |
| `Cheer` | — | `artmd.ini:13768` = 91,8,0,S | Sequence | — | R+M |
| `Crater` | read_bool | `artmd.ini:15661` = yes | 默认 `no`；SmudgeTypes/Animations | — | R+E+M |
| `Crawl` | — | `artmd.ini:13758` = 0,0,0 | — | — | R+? |
| `Crawls` | read_bool | `artmd.ini:116` = no | — | — | R+E+? |
| `CrawlSounds` | — | `artmd.ini:14354` = 2 TrexFoot | 默认 `none`；Sequence | — | R+M |
| `Damage` | read_ares_nullable_int, read_double_bits, rea... | `artmd.ini:14991` = 20 | 默认 `0`；Weapon/Particles/VoxelAnims/Animations | — | R+E+M |
| `DamageFireOffset0` | — | `artmd.ini:1164` = -26,27 | — | — | R+? |
| `DamageFireOffset1` | — | `artmd.ini:1165` = -2,-57 | — | — | R+? |
| `DamageFireOffset2` | — | `artmd.ini:1166` = 22,50 | — | — | R+? |
| `DamageFireOffset3` | — | `artmd.ini:1858` = -24,53 | — | — | R+? |
| `DamageLevels` | read_int | `artmd.ini:4055` = 2 | 默认 `1`；OverlayTypes | — | R+E+M |
| `DamageRadius` | read_int | `artmd.ini:14992` = 80 | 默认 `?`；Animations | — | R+E+M |
| `DelayedFireDelay` | read_int | `artmd.ini:4464` = 28 | 默认 `no`；BuildingTypes | — | R+E+M |
| `DemandLoad` | — | `artmd.ini:3334` = true | 默认 `no`；Animations/BuildingTypes | — | R+M |
| `DemandLoadBuildup` | — | `artmd.ini:1155` = true | 默认 `no`；BuildingTypes | — | R+M |
| `Deploy` | — | `artmd.ini:13945` = 164,15,0 | — | — | R+? |
| `Deployed` | — | `artmd.ini:14039` = 299,2,0 | — | — | R+? |
| `DeployedFire` | — | `artmd.ini:14132` = 292,7,0 | — | — | R+? |
| `DeployedIdle` | — | `artmd.ini:14160` = 0,0,0 | — | — | R+? |
| `DeployingAnim` | — | `artmd.ini:1225` = GAWEAP_2 | 默认 `none`；VehicleTypes | — | R+M |
| `DeployingAnimDamaged` | — | `artmd.ini:1423` = NAWEAP_2D | — | — | R+? |
| `DetailLevel` | read_int | `artmd.ini:4258` = 2 | 默认 `0`；Animations | — | R+E+M |
| `Die1` | — | `artmd.ini:13763` = 99,10,0 | — | — | R+? |
| `Die1Sounds` | — | `artmd.ini:14351` = 9 TrexDie | 默认 `none`；Sequence | — | R+M |
| `Die2` | — | `artmd.ini:13764` = 99,10,0 | — | — | R+? |
| `Die2Sounds` | — | `artmd.ini:14352` = 9 TrexDie | 默认 `none`；Sequence | — | R+M |
| `Die3` | — | `artmd.ini:13765` = 99,10,0 | — | — | R+? |
| `Die4` | — | `artmd.ini:13766` = 99,10,0 | — | — | R+? |
| `Die5` | — | `artmd.ini:13767` = 109,10,0 | — | — | R+? |
| `DisableShadowCache` | read_bool | `artmd.ini:993` = yes | 默认 `no`；VehicleTypes/AircraftTypes | — | R+E+M |
| `DisableVoxelCache` | read_bool | `artmd.ini:992` = yes | 默认 `no`；VehicleTypes/AircraftTypes | — | R+E+M |
| `DockingOffset0` | — | `artmd.ini:2044` = 0,-128,0 | — | — | R+? |
| `DockingOffset1` | — | `artmd.ini:2045` = 0,128,0 | — | — | R+? |
| `DockingOffset2` | — | `artmd.ini:2046` = 256,-128,0 | — | — | R+? |
| `DockingOffset3` | — | `artmd.ini:2047` = 256,128,0 | — | — | R+? |
| `DoubleThick` | read_bool | `artmd.ini:3747` = true | 默认 `no`；Animations | — | R+E+M |
| `Down` | — | `artmd.ini:13757` = 88,3,0 | InfantrySequences | — | R+M |
| `Elasticity` | read_double, read_double_bits | `artmd.ini:14987` = 0.0 | 默认 `0.75`；Projectiles | — | R+E+M |
| `ElitePrimaryFireFLH` | — | `artmd.ini:860` = 60,0,100 | 默认 `0,0,0`；InfantryTypes/VehicleTypes/Aircraf... | — | R+M |
| `EliteSecondaryFireFLH` | — | `artmd.ini:870` = 160,30,150 | 默认 `0,0,0`；InfantryTypes/VehicleTypes/Aircraf... | — | R+M |
| `EliteWeapon1FLH` | — | `artmd.ini:877` = 160,30,150 | — | — | R+? |
| `EliteWeapon2FLH` | — | `artmd.ini:878` = 160,30,150 | — | — | R+? |
| `EliteWeapon3FLH` | — | `artmd.ini:879` = 160,30,150 | — | — | R+? |
| `EliteWeapon4FLH` | — | `artmd.ini:880` = 160,30,150 | — | — | R+? |
| `EliteWeapon5FLH` | — | `artmd.ini:881` = 160,30,150 | — | — | R+? |
| `EliteWeapon6FLH` | — | `artmd.ini:882` = 160,30,150 | — | — | R+? |
| `End` | read_int | `artmd.ini:1592` = 20 | 默认 `0`；Animations | — | R+E+M |
| `ExpireAnim` | — | `artmd.ini:14990` = TWLT036 | 默认 `none`；VoxelAnims/Animations | — | R+M |
| `ExtraDamageStage` | — | `artmd.ini:3538` = no | — | — | R+? |
| `ExtraLight` | read_int | `artmd.ini:3653` = -100 | 默认 `0`；BuildingTypes | — | R+E+M |
| `FireFly` | — | `artmd.ini:14578` = 370,6,6 | — | — | R+? |
| `FireProne` | read_int | `artmd.ini:13760` = 0,0,0 | InfantryTypes | — | R+E+M |
| `FireUp` | read_int | `artmd.ini:118` = 2 | InfantryTypes | — | R+E+M |
| `FireUpSounds` | — | `artmd.ini:13858` = 2 SlaveAttack | 默认 `none`；Sequence | — | R+M |
| `FiringFrames` | read_int | `artmd.ini:679` = 6 | VehicleTypes | — | R+E+M |
| `Flat` | read_bool | `artmd.ini:2021` = yes | 默认 `no`；BuildingTypes/Projectiles/Animations | — | R+E+M |
| `Fly` | — | `artmd.ini:14576` = 292,6,6 | 默认 `none`；Sequence | — | R+M |
| `ForceBigCraters` | read_bool | `artmd.ini:15732` = yes | 默认 `no`；Animations | — | R+E+M |
| `Foundation` | read_string | `artmd.ini:1153` = 3x2 | 默认 `1x1`；BuildingTypes/TerrainTypes | — | R+E+M |
| `FreeBuildup` | — | `artmd.ini:1156` = true | 默认 `no`；BuildingTypes | — | R+M |
| `GateStages` | read_int | `artmd.ini:4212` = 9 | — | — | R+E+? |
| `Guard` | — | `artmd.ini:13753` = 0,1,1 | InfantrySequences | — | R+M |
| `Height` | read_int | `artmd.ini:1152` = 12 | BuildingTypes/SmudgeTypes/Header/RandomMap | — | R+E+M |
| `HideIfNoOre` | read_bool | `artmd.ini:19241` = true | Animations | — | R+E+M |
| `Hover` | — | `artmd.ini:14577` = 292,6,6 | 默认 `100%`；LandTypes | — | R+M |
| `Idle1` | — | `artmd.ini:13761` = 91,8,0,S | — | — | R+? |
| `Idle2` | — | `artmd.ini:13762` = 91,8,0,S | — | — | R+? |
| `Idle2Sounds` | — | `artmd.ini:14350` = 6 TrexRoar | 默认 `none`；Sequence | — | R+M |
| `IdleAnim` | — | `artmd.ini:1641` = YACNST_C | — | — | R+? |
| `IdleAnimDamaged` | — | `artmd.ini:1642` = YACNST_CD | 默认 `none`；BuildingTypes | — | R+M |
| `IdleAnimPowered` | — | `artmd.ini:2695` = no | 默认 `yes`；BuildingTypes | — | R+M |
| `IdleAnimTwo` | — | `artmd.ini:2509` = YAGRND_C | — | — | R+? |
| `IdleAnimTwoDamaged` | — | `artmd.ini:2510` = YAGRND_CD | — | — | R+? |
| `IdleAnimTwoZAdjust` | — | `artmd.ini:2511` = -30 | — | — | R+? |
| `IdleAnimYSort` | — | `artmd.ini:1644` = 650 | 默认 `0`；BuildingTypes | — | R+M |
| `IdleAnimZAdjust` | — | `artmd.ini:1643` = -135 | 默认 `0`；BuildingTypes | — | R+M |
| `Image` | read_int, read_name, read_string | `artmd.ini:122` = LUNR | — | — | R+E+? |
| `IsAnimatedTiberium` | read_bool | `artmd.ini:19233` = yes | 默认 `no`；Animations | — | R+E+M |
| `IsAnimDelayedFire` | read_bool | `artmd.ini:4463` = yes | 默认 `no`；BuildingTypes | — | R+E+M |
| `IsFlamingGuy` | read_bool | `artmd.ini:19245` = true | 默认 `no`；Animations | — | R+E+M |
| `IsMeteor` | read_bool | `artmd.ini:19069` = true | 默认 `no`；Animations | — | R+E+M |
| `IsTiberium` | read_bool | `artmd.ini:19091` = true | 默认 `no`；Animations | — | R+E+M |
| `Layer` | read_string | `artmd.ini:1200` = ground | 默认 `air`；Animations | — | R+E+M |
| `LineTrailColor` | read_color_rgb | `artmd.ini:14750` = 208,208,208 | 默认 `[AudioVisual]►LineTra...`；Objects | — | R+E+M |
| `LineTrailColorDecrement` | read_int | `artmd.ini:14751` = 12 | 默认 `16`；Objects | — | R+E+M |
| `LoopCount` | read_int | `artmd.ini:1198` = -1 | 默认 `1`；Animations | — | R+E+M |
| `LoopEnd` | read_int | `artmd.ini:1197` = 32 | 默认 `last frame of the ani...`；Animations | — | R+E+M |
| `LoopStart` | read_int | `artmd.ini:1196` = 0 | 默认 `0`；Animations | — | R+E+M |
| `LowPower` | — | `artmd.ini:3315` = NANRCT_P | 默认 `none`；BuildingTypes | — | R+M |
| `LowPowerDamaged` | — | `artmd.ini:3316` = NANRCT_PD | 默认 `none`；BuildingTypes | — | R+M |
| `LowPowerPowered` | — | `artmd.ini:3317` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `MakeInfantry` | read_int | `artmd.ini:15472` = 0 | 默认 `-1`；Animations | — | R+E+M |
| `MaxXYVel` | read_double_bits | `artmd.ini:14988` = 25.0 | 默认 `15.0`；VoxelAnims/Animations | — | R+E+M |
| `MidPoint` | — | `artmd.ini:4857` = 66 | 默认 `0 (auto-detect)`；Animations | — | R+M |
| `MinZVel` | read_double_bits | `artmd.ini:14989` = 25.0 | 默认 `3.5`；VoxelAnims/Animations | — | R+E+M |
| `MuzzleFlash0` | — | `artmd.ini:4081` = 103,38 | — | — | R+? |
| `MuzzleFlash1` | — | `artmd.ini:4082` = -34,7 | — | — | R+? |
| `MuzzleFlash2` | — | `artmd.ini:4083` = 39,-8 | — | — | R+? |
| `MuzzleFlash3` | — | `artmd.ini:4084` = 41,98 | — | — | R+? |
| `MuzzleFlash4` | — | `artmd.ini:4085` = 4,45 | — | — | R+? |
| `MuzzleFlash5` | — | `artmd.ini:4086` = 88,68 | — | — | R+? |
| `MuzzleFlash6` | — | `artmd.ini:4087` = 86,-4 | — | — | R+? |
| `MuzzleFlash7` | — | `artmd.ini:4088` = 78,36 | — | — | R+? |
| `MuzzleFlash8` | — | `artmd.ini:4089` = -9,67 | — | — | R+? |
| `MuzzleFlash9` | — | `artmd.ini:4090` = 122,55 | — | — | R+? |
| `NewTheater` | read_bool | `artmd.ini:1157` = yes | 默认 `no`；Objects | — | R+E+M |
| `Next` | — | `artmd.ini:15624` = BURN-S | — | — | R+? |
| `Normalized` | read_bool | `artmd.ini:1150` = yes | 默认 `false`；Animations/VoxelAnims/Technoes | — | R+E+M |
| `NormalZAdjust` | read_int | `artmd.ini:4889` = -10 | 默认 `0`；BuildingTypes | — | R+E+M |
| `NumParticles` | read_int | `artmd.ini:15463` = 3 | 默认 `1`；Animations | — | R+E+M |
| `OccupyHeight` | read_int | `artmd.ini:1163` = 5 | 默认 `2`；BuildingTypes | — | R+E+M |
| `Palette` | read_name | `artmd.ini:5941` = lib | — | — | R+E+? |
| `Panic` | — | `artmd.ini:13790` = 8,6,6 | Sequence | — | R+M |
| `Paradrop` | — | `artmd.ini:13789` = 292,1,0 | Sequence | — | R+M |
| `PBarrelLength` | — | `artmd.ini:611` = 192 | 默认 `0`；VehicleTypes/BuildingTypes | — | R+M |
| `PBarrelThickness` | — | `artmd.ini:4926` = 48 | — | — | R+? |
| `PingPong` | read_bool | `artmd.ini:16714` = yes | 默认 `no`；Animations | — | R+E+M |
| `PowerUp1LocXX` | — | `artmd.ini:3169` = 0 | — | — | R+? |
| `PowerUp1LocYY` | — | `artmd.ini:3170` = 0 | — | — | R+? |
| `PowerUp1LocZZ` | — | `artmd.ini:3171` = -30 | — | — | R+? |
| `PowerUp1YSort` | — | `artmd.ini:3172` = -5 | — | — | R+? |
| `PowerUp2LocXX` | — | `artmd.ini:3173` = -24 | — | — | R+? |
| `PowerUp2LocYY` | — | `artmd.ini:3174` = -12 | — | — | R+? |
| `PowerUp2LocZZ` | — | `artmd.ini:3175` = -42 | — | — | R+? |
| `PowerUp2YSort` | — | `artmd.ini:3176` = 50 | — | — | R+? |
| `PrimaryFireDualOffset` | read_bool | `artmd.ini:4557` = true | — | — | R+E+? |
| `PrimaryFireFLH` | — | `artmd.ini:119` = 100,0,120 | 默认 `0,0,0`；InfantryTypes/VehicleTypes/Aircraf... | — | R+M |
| `PrimaryFirePixelOffset` | — | `artmd.ini:4436` = 11,-26 | 默认 `0,0`；BuildingTypes | — | R+M |
| `ProductionAnim` | — | `artmd.ini:1612` = GACNST_B | 默认 `none`；BuildingTypes | — | R+M |
| `ProductionAnimDamaged` | — | `artmd.ini:1613` = GACNST_BD | 默认 `none`；BuildingTypes | — | R+M |
| `ProductionAnimYSort` | — | `artmd.ini:1615` = 543 | 默认 `0`；BuildingTypes | — | R+M |
| `ProductionAnimZAdjust` | — | `artmd.ini:1614` = -10 | 默认 `0`；BuildingTypes | — | R+M |
| `Prone` | — | `artmd.ini:13754` = 74,1,0 | InfantrySequences | — | R+M |
| `PsiWarning` | read_bool | `artmd.ini:16202` = yes | 默认 `no`；Animations | — | R+E+M |
| `QueueingCell` | read_minmax | `artmd.ini:1716` = 4,1 | — | — | R+E+? |
| `RandomLoopDelay` | read_minmax | `artmd.ini:19239` = 120,300 | 默认 `0,0`；Animations | — | R+E+M |
| `RandomRate` | read_minmax | `artmd.ini:14997` = 220,600 | 默认 `0,0`；Animations | — | R+E+M |
| `Rate` | read_double, read_int | `artmd.ini:1199` = 200 | 默认 `900`；Animations | — | R+E+M |
| `Ready` | — | `artmd.ini:13752` = 0,1,1 | InfantrySequences | — | R+M |
| `Recoilless` | — | `artmd.ini:4924` = yes | 默认 `no`；BuildingTypes | — | R+M |
| `Remapable` | — | `artmd.ini:117` = yes | 默认 `no` | — | R+M |
| `RemoveOccupy` | — | `artmd.ini:1585` = -1,-3 | — | — | R+? |
| `RemoveOccupy1` | — | `artmd.ini:1248` = 0,-1 | — | — | R+? |
| `RemoveOccupy2` | — | `artmd.ini:1249` = 1,-1 | — | — | R+? |
| `RemoveOccupy3` | — | `artmd.ini:1250` = 2,-1 | — | — | R+? |
| `RemoveOccupy4` | — | `artmd.ini:1251` = 3,-1 | — | — | R+? |
| `RemoveOccupy5` | — | `artmd.ini:1252` = 2,0 | — | — | R+? |
| `RemoveOccupy6` | — | `artmd.ini:1253` = 2,1 | — | — | R+? |
| `RemoveOccupy7` | — | `artmd.ini:1254` = 3,1 | — | — | R+? |
| `RemoveOccupy8` | — | `artmd.ini:1255` = 4,1 | — | — | R+? |
| `Report` | — | `artmd.ini:4392` = FIRSTRM1 | 默认 `none`；Weapon/Animations | — | R+M |
| `Reverse` | read_bool | `artmd.ini:5091` = yes | 默认 `no`；Animations | — | R+E+M |
| `RoofDeployingAnim` | — | `artmd.ini:1242` = GAWEAP_3 | 默认 `none`；BuildingTypes | — | R+M |
| `RoofDeployingAnimDamaged` | — | `artmd.ini:1438` = NAWEAP_4D | — | — | R+? |
| `Rotates` | read_bool | `artmd.ini:14753` = yes | 默认 `no`；Projectiles | — | R+E+M |
| `RunningFrames` | read_int | `artmd.ini:19246` = 6 | 默认 `0`；Animations | — | R+E+M |
| `Scorch` | read_bool | `artmd.ini:15434` = yes | 默认 `no`；Animations | — | R+E+M |
| `SecondaryFire` | read_int | `artmd.ini:212` = 7 | InfantryTypes | — | R+E+M |
| `SecondaryFireFLH` | — | `artmd.ini:174` = 90,0,175 | 默认 `0,0,0`；InfantryTypes/VehicleTypes/Aircraf... | — | R+M |
| `SecondaryProne` | read_int | `artmd.ini:14093` = 217,6,6 | InfantryTypes | — | R+E+M |
| `SecondSpawnOffset` | read_coord3 | `artmd.ini:672` = -70,0,0 | 默认 `no`；Technoes | — | R+E+M |
| `Sequence` | read_name, read_string | `artmd.ini:115` = RocketeerSequence | 默认 `same as section name`；InfantryTypes | — | R+E+M |
| `Shadow` | read_bool | `artmd.ini:1704` = yes | 默认 `yes`；Projectiles/Animations | — | R+E+M |
| `ShadowIndex` | read_int | `artmd.ini:997` = 2 | 默认 `0`；Technos | — | R+E+M |
| `ShouldFogRemove` | read_bool | `artmd.ini:19017` = false | 默认 `yes`；Animations | — | R+E+M |
| `ShouldUseCellDrawer` | read_bool | `artmd.ini:4391` = false | 默认 `yes`；Animations | — | R+E+M |
| `Shovel` | — | `artmd.ini:13847` = 116,6,6 | — | — | R+? |
| `SiloDamage` | read_bool | `artmd.ini:2008` = yes | 默认 `no`；BuildingTypes | — | R+E+M |
| `SpawnCount` | read_int | `artmd.ini:19071` = 5 | VoxelAnims/Animations | — | R+E+M |
| `SpawnDelay` | read_int | `artmd.ini:728` = 2 | 默认 `3`；AircraftTypes/Projectiles | — | R+E+M |
| `Spawns` | read_bool | `artmd.ini:19070` = METDEBRI | 默认 `none`；Technos | — | R+E+M |
| `SpawnsParticle` | read_string | `artmd.ini:15462` = VirusCloud1 | 默认 `None ( see below)`；Animations | — | R+E+M |
| `SpecialAnim` | — | `artmd.ini:1739` = NAREFNOR | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimDamaged` | — | `artmd.ini:2013` = GASILO_AD | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimFour` | — | `artmd.ini:5052` = NATBNK_B2 | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimFourDamaged` | — | `artmd.ini:5053` = NATBNK_B2D | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimFourZAdjust` | — | `artmd.ini:5054` = 0 | — | — | R+? |
| `SpecialAnimPowered` | — | `artmd.ini:4461` = no | 默认 `yes`；BuildingTypes | — | R+M |
| `SpecialAnimPoweredLight` | — | `artmd.ini:4462` = yes | 默认 `no`；BuildingTypes | — | R+M |
| `SpecialAnimThree` | — | `artmd.ini:2717` = NAYARD_S3 | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimThreeDamaged` | — | `artmd.ini:2718` = NAYARD_S3D | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimThreeYSort` | — | `artmd.ini:2720` = 543 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialAnimThreeZAdjust` | — | `artmd.ini:2719` = -77 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialAnimTwo` | — | `artmd.ini:2713` = NAYARD_S2 | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimTwoDamaged` | — | `artmd.ini:2714` = NAYARD_S2D | 默认 `none`；BuildingTypes | — | R+M |
| `SpecialAnimTwoYSort` | — | `artmd.ini:2716` = 543 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialAnimTwoZAdjust` | — | `artmd.ini:2715` = -77 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialAnimYSort` | — | `artmd.ini:1789` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialAnimZAdjust` | — | `artmd.ini:1740` = -50 | 默认 `0`；BuildingTypes | — | R+M |
| `SpecialZOverlay` | — | `artmd.ini:4211` = GAGATEZA | 默认 `none`；BuildingTypes | — | R+M |
| `Start` | read_int | `artmd.ini:1334` = 1 | 默认 `0`；Animations | — | R+E+M |
| `StartSound` | read_name, read_type_name | `artmd.ini:2188` = GeneticMutatorOpen | 默认 `none`；SuperWeaponTypes | — | R+E+M |
| `Sticky` | read_bool | `artmd.ini:15605` = yes | 默认 `no`；Animations | — | R+E+M |
| `SuperAnim` | — | `artmd.ini:2124` = YAGNTC_E | 默认 `no`；BuildingTypes | — | R+M |
| `SuperAnimDamaged` | — | `artmd.ini:2125` = YAGNTC_ED | 默认 `none`；BuildingTypes | — | R+M |
| `SuperAnimFour` | — | `artmd.ini:2133` = YAGNTC_H | — | — | R+? |
| `SuperAnimFourDamaged` | — | `artmd.ini:2134` = YAGNTC_HD | 默认 `none`；BuildingTypes | — | R+M |
| `SuperAnimFourPowered` | — | `artmd.ini:2139` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `SuperAnimFourYSort` | — | `artmd.ini:2437` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimFourZAdjust` | — | `artmd.ini:2135` = -50 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimPowered` | — | `artmd.ini:2136` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `SuperAnimThree` | — | `artmd.ini:2130` = YAGNTC_G | — | — | R+? |
| `SuperAnimThreeDamaged` | — | `artmd.ini:2131` = YAGNTC_GD | 默认 `none`；BuildingTypes | — | R+M |
| `SuperAnimThreePowered` | — | `artmd.ini:2138` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `SuperAnimThreePoweredEffect` | — | `artmd.ini:2143` = true | 默认 `no`；BuildingTypes | — | R+M |
| `SuperAnimThreeYSort` | — | `artmd.ini:2433` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimThreeZAdjust` | — | `artmd.ini:2132` = -50 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimTwo` | — | `artmd.ini:2127` = YAGNTC_F | — | — | R+? |
| `SuperAnimTwoDamaged` | — | `artmd.ini:2128` = YAGNTC_FD | 默认 `none`；BuildingTypes | — | R+M |
| `SuperAnimTwoPowered` | — | `artmd.ini:2137` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `SuperAnimTwoYSort` | — | `artmd.ini:2429` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimTwoZAdjust` | — | `artmd.ini:2129` = -50 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimYSort` | — | `artmd.ini:2425` = 724 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperAnimZAdjust` | — | `artmd.ini:2126` = -200 | 默认 `0`；BuildingTypes | — | R+M |
| `SuperLowPower` | — | `artmd.ini:2145` = YAGNTC_P | 默认 `none`；BuildingTypes | — | R+M |
| `SuperLowPowerDamaged` | — | `artmd.ini:2146` = YAGNTC_PD | 默认 `none`；BuildingTypes | — | R+M |
| `SuperLowPowerPowered` | — | `artmd.ini:2147` = false | 默认 `yes`；BuildingTypes | — | R+M |
| `Swim` | — | `artmd.ini:13986` = 388,6,6 | InfantrySequences | — | R+M |
| `TerrainPalette` | read_bool | `artmd.ini:3537` = yes | 默认 `no`；BuildingTypes | — | R+E+M |
| `Theater` | read_bool, read_name | `artmd.ini:4167` = yes | 默认 `no`；Objects | — | R+E+M |
| `TiberiumChainReaction` | read_bool | `artmd.ini:15692` = yes | 默认 `no`；Animations | — | R+E+M |
| `TiberiumSpawnType` | — | `artmd.ini:19121` = TIB01 | Animations | — | R+M |
| `TiberiumSpreadRadius` | read_int | `artmd.ini:19159` = 0 | Animations | — | R+E+M |
| `Tiled` | read_bool | `artmd.ini:15856` = yes | Animations | — | R+E+M |
| `ToOverlay` | — | `artmd.ini:4054` = GASAND | 默认 `no`；BuildingTypes | — | R+M |
| `Trailer` | read_string | `artmd.ini:14763` = YURICNTL | — | — | R+E+? |
| `TrailerAnim` | — | `artmd.ini:15000` = SMOKEY2 | 默认 `none`；VoxelAnims/Animations | — | R+M |
| `TrailerSeperation` | read_int | `artmd.ini:15001` = 2 | 默认 `0`；Animations | — | R+E+M |
| `Translucency` | read_int | `artmd.ini:15613` = 25 | 默认 `0`；Animations/Particles | — | R+E+M |
| `TranslucencyDetailLevel` | read_int | `artmd.ini:15499` = 1 | 默认 `0`；Animations | — | R+E+M |
| `Translucent` | read_bool | `artmd.ini:14892` = yes | 默认 `no`；Animations | — | R+E+M |
| `Tread` | — | `artmd.ini:13985` = 340,6,6 | InfantrySequences | — | R+M |
| `Tumble` | — | `artmd.ini:14579` = 340,15,0 | — | — | R+? |
| `TurretNotExportedOnGround` | — | `artmd.ini:3689` = yes | — | — | R+? |
| `TurretOffset` | read_int | `artmd.ini:629` = 50 | 默认 `0`；Technoes | — | R+E+M |
| `Undeploy` | — | `artmd.ini:14040` = 301,6,0 | — | — | R+? |
| `UnderDoorAnim` | — | `artmd.ini:1233` = GAWEAP_1 | 默认 `none`；BuildingTypes | — | R+M |
| `UnderDoorAnimDamaged` | — | `artmd.ini:1428` = NAWEAP_1D | — | — | R+? |
| `UnderDoorAnimZAdjust` | — | `artmd.ini:1429` = -45 | — | — | R+? |
| `UnderRoofDoorAnim` | — | `artmd.ini:1243` = GAWEAP_4 | 默认 `none`；BuildingTypes | — | R+M |
| `UnderRoofDoorAnimDamaged` | — | `artmd.ini:1440` = NAWEAP_3D | — | — | R+? |
| `Up` | — | `artmd.ini:13759` = 89,1,0 | — | — | R+? |
| `UseBuffer` | read_bool | `artmd.ini:991` = yes | 默认 `no`；VehicleTypes/AircraftTypes | — | R+E+M |
| `UseLineTrail` | read_bool | `artmd.ini:14749` = yes | Projectiles/VehicleTypes/AircraftTypes/VoxelA... | — | R+E+M |
| `UseNormalLight` | read_bool | `artmd.ini:14980` = yes | 默认 `no`；Animations | — | R+E+M |
| `Voxel` | read_bool | `artmd.ini:606` = yes | — | — | R+E+? |
| `Walk` | — | `artmd.ini:13755` = 8,6,6 | InfantrySequences | — | R+M |
| `WalkFrames` | read_int | `artmd.ini:678` = 6 | 默认 `12`；VehicleTypes | — | R+E+M |
| `WalkSounds` | — | `artmd.ini:14353` = 2 TrexFoot | 默认 `none`；Sequence | — | R+M |
| `Warhead` | read_string | `artmd.ini:14993` = HE | Weapon/VoxelAnims/Particles | — | R+E+M |
| `Weapon10FLH` | — | `artmd.ini:809` = 72,0,160 | — | — | R+? |
| `Weapon11FLH` | — | `artmd.ini:810` = 72,0,160 | — | — | R+? |
| `Weapon12FLH` | — | `artmd.ini:811` = 72,0,160 | — | — | R+? |
| `Weapon13FLH` | — | `artmd.ini:812` = 72,0,160 | — | — | R+? |
| `Weapon14FLH` | — | `artmd.ini:813` = 72,0,160 | — | — | R+? |
| `Weapon15FLH` | — | `artmd.ini:814` = 72,0,160 | — | — | R+? |
| `Weapon16FLH` | — | `artmd.ini:815` = 72,0,160 | — | — | R+? |
| `Weapon17FLH` | — | `artmd.ini:816` = 64,48,180 | — | — | R+? |
| `Weapon1FLH` | — | `artmd.ini:800` = 64,48,180 | — | — | R+? |
| `Weapon2FLH` | — | `artmd.ini:801` = 88,0,176 | — | — | R+? |
| `Weapon3FLH` | — | `artmd.ini:802` = 72,0,160 | — | — | R+? |
| `Weapon4FLH` | — | `artmd.ini:803` = 72,0,160 | — | — | R+? |
| `Weapon5FLH` | — | `artmd.ini:804` = 72,0,160 | — | — | R+? |
| `Weapon6FLH` | — | `artmd.ini:805` = 72,0,160 | — | — | R+? |
| `Weapon7FLH` | — | `artmd.ini:806` = 72,0,160 | — | — | R+? |
| `Weapon8FLH` | — | `artmd.ini:807` = 72,0,160 | — | — | R+? |
| `Weapon9FLH` | — | `artmd.ini:808` = 72,0,160 | — | — | R+? |
| `WetAttack` | — | `artmd.ini:13987` = 436,6,6 | 默认 `0,0,0 (Sequence)`；Sequence | — | R+M |
| `WetDie1` | — | `artmd.ini:13990` = 514,15,0 | — | — | R+? |
| `WetDie2` | — | `artmd.ini:13991` = 529,15,0 | — | — | R+? |
| `WetIdle1` | — | `artmd.ini:13988` = 484,15,0,S | — | — | R+? |
| `WetIdle2` | — | `artmd.ini:13989` = 499,15,0,E | — | — | R+? |
| `YDrawOffset` | read_int | `artmd.ini:4407` = -20 | 默认 `0`；Animations | — | R+E+M |
| `YSortAdjust` | read_int | `artmd.ini:14894` = -288 | 默认 `0`；Animations | — | R+E+M |
| `ZAdjust` | read_int | `artmd.ini:14981` = -512 | 默认 `0`；Animations | — | R+E+M |
| `ZShapePointMove` | read_minmax | `artmd.ini:1221` = 30,15 | 默认 `0,0`；BuildingTypes | — | R+E+M |

## 命名族速查

- 动画槽位：`ActiveAnim*` 25 个、`SpecialAnim*` 17 个、`SuperAnim*` 21 个、`IdleAnim*` 8 个、`ProductionAnim*` 4 个；`Two`/`Three`/`Four` 是槽位号，`Damaged`/`Powered`/`PoweredLight`、`Y`/`YSort`/`ZAdjust` 是槽位的变体与偏移。
- 开火/炮口：`AlternateFLH0..4` 5 个、`MuzzleFlash0..9` 10 个、`Weapon1FLH..Weapon17FLH` 17 个、`EliteWeapon*FLH` 6 个，另有 `Primary`/`Secondary`/`Elite*FireFLH`。
- 建筑遮挡：`AddOccupy1..8` 8 个、`RemoveOccupy1..8` 8 个，与 `CanHideThings`/`CanBeHidden`、`OccupyHeight` 配合 `Foundation`/`Height` 决定「建筑后隐藏」。
- 本快照里没有 VERA20K `.read_*` 读取点的键有 230 个，表里显示 `—`；不等于原版不读，序列/字典驱动的读取可能不在扫描内。

## 数据来源

- `data/retail/artmd.ini`（19605 行、1582 节）
- `data/reports/field-catalog.json`（R/E/M 合并、样本与读取器）
- `data/index/artmd.ini.json`（无损行级索引）

## 状态

已按 catalog 填充 333 个字段键；数字键与动画引擎细节分别看 catalog 与
`data/vera20k/docs/` 的对应主题页。
