# 02 · 全局节（generated）

由 `scripts/build_field_catalog.py --references` 从 `data/index/rulesmd.ini.json` + `data/reports/field-catalog.json` 生成；不要手改。

标记（`+` 连接）：`R` 官方零售 · `E` 引擎实现 · `M` ModEnc 社区 · `R+?` 零售无解释 · `R+E+?` 有 R+E 但无 M · `F` FA2（不作权威）· `C` 交叉核对。`registry_index`（数字键）不进入字段表，见 catalog 的 `kind=registry_index`。

列含义：`类型/读取器` 来自 VERA20K `.read_*` 扫描；`官方零售样本` 是 `rulesmd.ini:line` 的值；`ModEnc 默认/解释` 只解释、不是零售值（已去 wikitext）；`扩展` 只对 `engine_only` 键显示 `ares`/`phobos`/`engine_unclassified`，零售键一律 `—`（reader 仍见 catalog 的 `engine.readers`）。

## [General]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `UIName` | read_name, read_string | `rulesmd.ini:11` = Name:General | 默认 `none`；General/InfantryTypes/VehicleTypes/... | — | R+E+M |
| `Name` | read_comma_hex_utf16, read_name, read_string | `rulesmd.ini:12` = Red Alert 2 Yuri's Revenge --... | 默认 `none`；General/Houses/Countries/TechnoType... | — | R+E+M |
| `VeteranRatio` | read_double | `rulesmd.ini:15` = 3.0 | 默认 `10, 5, 3` | — | R+E+M |
| `VeteranCombat` | read_double | `rulesmd.ini:16` = 1.1 | 默认 `1.0`；General | — | R+E+M |
| `VeteranSpeed` | read_double | `rulesmd.ini:17` = 1.2 | 默认 `1.0` | — | R+E+M |
| `VeteranSight` | read_double | `rulesmd.ini:18` = 0.0 | 默认 `1.0`；General | — | R+E+M |
| `VeteranArmor` | read_double | `rulesmd.ini:19` = 1.5 | 默认 `1.0`；General | — | R+E+M |
| `VeteranROF` | read_double | `rulesmd.ini:20` = 0.6 | 默认 `1.0`；General | — | R+E+M |
| `VeteranCap` | read_double | `rulesmd.ini:21` = 2 | 默认 `2` | — | R+E+M |
| `InitialVeteran` | read_bool | `rulesmd.ini:22` = no | 默认 `no`；SpecialFlags | — | R+E+M |
| `RefundPercent` | read_double | `rulesmd.ini:25` = 50% | 默认 `50%`；General | — | R+E+M |
| `ReloadRate` | read_ares_nullable_double_bits, read_double | `rulesmd.ini:26` = .3 | 默认 `0.05`；General/AircraftTypes | — | R+E+M |
| `RepairPercent` | read_double | `rulesmd.ini:27` = 15% | 默认 `25%`；General | — | R+E+M |
| `RepairRate` | read_double | `rulesmd.ini:28` = .016 | 默认 `0.016`；General | — | R+E+M |
| `RepairStep` | read_int | `rulesmd.ini:29` = 8 | 默认 `5`；General | — | R+E+M |
| `URepairRate` | read_double_bits | `rulesmd.ini:30` = .016 | 默认 `0.016`；General | — | R+E+M |
| `IRepairRate` | read_double_bits | `rulesmd.ini:31` = .001 | 默认 `0.016`；General | — | R+E+M |
| `IRepairStep` | read_int | `rulesmd.ini:32` = 20 | 默认 `1`；General | — | R+E+M |
| `TiberiumHeal` | read_bool, read_double | `rulesmd.ini:33` = .010 | 默认 `?`；General | — | R+E+M |
| `SelfHealInfantryFrames` | read_int | `rulesmd.ini:34` = 50 | 默认 `50`；General | — | R+E+M |
| `SelfHealInfantryAmount` | read_int | `rulesmd.ini:35` = 20 | 默认 `20`；General | — | R+E+M |
| `SelfHealUnitFrames` | read_int | `rulesmd.ini:36` = 75 | 默认 `75`；General | — | R+E+M |
| `SelfHealUnitAmount` | read_int | `rulesmd.ini:37` = 5 | 默认 `5`；General | — | R+E+M |
| `BuildSpeed` | read_double_bits, read_string | `rulesmd.ini:41` = .7 | 已收录 | — | R+E+M |
| `BuildupTime` | read_ares_nullable_double_bits, read_double | `rulesmd.ini:42` = .06 | 默认 `.05`；General/BuildingTypes | — | R+E+M |
| `GrowthRate` | read_double | `rulesmd.ini:43` = 5 | General | — | R+E+M |
| `TiberiumGrows` | — | `rulesmd.ini:44` = yes | 默认 `yes`；MultiplayerDefaults/MultiplayerDialo... | — | R+M |
| `TiberiumSpreads` | — | `rulesmd.ini:45` = yes | SpecialFlags | — | R+M |
| `SeparateAircraft` | read_bool | `rulesmd.ini:46` = yes | General | — | R+E+M |
| `SurvivorRate` | — | `rulesmd.ini:47` = .4 | General | — | R+M |
| `AlliedSurvivorDivisor` | — | `rulesmd.ini:48` = 500 | 已收录 | — | R+M |
| `SovietSurvivorDivisor` | — | `rulesmd.ini:49` = 250 | 已收录 | — | R+M |
| `ThirdSurvivorDivisor` | — | `rulesmd.ini:50` = 750 | 已收录 | — | R+M |
| `PlacementDelay` | read_double | `rulesmd.ini:51` = .05 | 默认 `0`；General | — | R+E+M |
| `WeedCapacity` | read_int | `rulesmd.ini:52` = 56 | 默认 `0`；General | — | R+E+M |
| `CurleyShuffle` | read_bool | `rulesmd.ini:55` = yes | 默认 `yes`；General | — | R+E+M |
| `BaseBias` | — | `rulesmd.ini:56` = 2 | 默认 `1.0`；General | — | R+M |
| `BaseDefenseDelay` | read_double | `rulesmd.ini:57` = .25 | 默认 `0`；General | — | R+E+M |
| `CloseEnough` | read_range | `rulesmd.ini:58` = 2.25 | 默认 `0`；General | — | R+E+M |
| `DamageDelay` | read_double | `rulesmd.ini:59` = 1 | 默认 `1.0`；General | — | R+E+M |
| `GameSpeedBias` | read_double | `rulesmd.ini:60` = 1.6 | 默认 `1.0`；General | — | R+E+M |
| `Stray` | read_range | `rulesmd.ini:62` = 2.0 | General | — | R+E+M |
| `RelaxedStray` | read_range | `rulesmd.ini:63` = 3.0 | 已收录 | — | R+E+M |
| `CloakDelay` | read_double | `rulesmd.ini:64` = .02 | 默认 `0.0`；General | — | R+E+M |
| `SuspendDelay` | read_double | `rulesmd.ini:65` = 2 | General | — | R+E+M |
| `SuspendPriority` | read_int | `rulesmd.ini:66` = 1 | General | — | R+E+M |
| `FlightLevel` | read_int | `rulesmd.ini:67` = 1500 | 默认 `for TechnoTypes, 600(...`；General/Technos | — | R+E+M |
| `ParachuteMaxFallRate` | read_int | `rulesmd.ini:68` = -3 | 默认 `0`；General | — | R+E+M |
| `NoParachuteMaxFallRate` | read_int | `rulesmd.ini:69` = -100 | 默认 `0`；General | — | R+E+M |
| `GuardModeStray` | read_range | `rulesmd.ini:70` = 2.0 | 已收录 | — | R+E+M |
| `MissileSpeedVar` | — | `rulesmd.ini:73` = .25 | General | — | R+M |
| `MissileROTVar` | read_double | `rulesmd.ini:74` = .25 | General | — | R+E+M |
| `MissileSafetyAltitude` | read_int | `rulesmd.ini:75` = 750 | 默认 `0`；General | — | R+E+M |
| `TeamDelays` | read_int_list | `rulesmd.ini:78` = 2000,2500,3500 | General | — | R+E+M |
| `AIHateDelays` | read_int_list | `rulesmd.ini:81` = 30,50,70 | General | — | R+E+M |
| `AIAlternateProductionCreditCutoff` | read_int | `rulesmd.ini:82` = 1000 | 默认 `0`；General | — | R+E+M |
| `NodAIBuildsWalls` | — | `rulesmd.ini:84` = no | — | — | R+? |
| `AIBuildsWalls` | — | `rulesmd.ini:85` = no | 默认 `true`；General | — | R+M |
| `MultiplayerAICM` | read_int_list | `rulesmd.ini:88` = 400,0,0 | General | — | R+E+M |
| `AIVirtualPurifiers` | read_int_list | `rulesmd.ini:89` = 4,2,0 | General | — | R+E+M |
| `AISlaveMinerNumber` | — | `rulesmd.ini:90` = 4,3,2 | General | — | R+M |
| `HarvestersPerRefinery` | read_int_list | `rulesmd.ini:91` = 2,2,1 | 已收录 | — | R+E+M |
| `AIExtraRefineries` | — | `rulesmd.ini:92` = 2,1,0 | General | — | R+M |
| `HealScanRadius` | — | `rulesmd.ini:93` = 10 | General | — | R+M |
| `FillEarliestTeamProbability` | read_int_list | `rulesmd.ini:95` = 100,100,100 | General | — | R+E+M |
| `MinimumAIDefensiveTeams` | read_int_list | `rulesmd.ini:98` = 1,1,1 | General | — | R+E+M |
| `MaximumAIDefensiveTeams` | read_int_list | `rulesmd.ini:99` = 2,2,2 | General | — | R+E+M |
| `TotalAITeamCap` | read_int_list | `rulesmd.ini:100` = 30,30,30 | 默认 `0,0,0`；General | — | R+E+M |
| `UseMinDefenseRule` | read_bool | `rulesmd.ini:101` = yes | General | — | R+E+M |
| `DissolveUnfilledTeamDelay` | read_int | `rulesmd.ini:102` = 5000 | 已收录 | — | R+E+M |
| `LargeVisceroid` | read_bool | `rulesmd.ini:104` = VISC_LRG | General | — | R+E+M |
| `SmallVisceroid` | read_bool | `rulesmd.ini:105` = VISC_SML | General | — | R+E+M |
| `AIIonCannonConYardValue` | — | `rulesmd.ini:115` = 100,100,100 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonWarFactoryValue` | — | `rulesmd.ini:116` = 100,100,100 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonPowerValue` | — | `rulesmd.ini:117` = 60,100,100 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonTechCenterValue` | — | `rulesmd.ini:118` = 100,100,100 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonEngineerValue` | — | `rulesmd.ini:119` = 1,1,1 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonThiefValue` | — | `rulesmd.ini:120` = 1,1,1 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonHarvesterValue` | — | `rulesmd.ini:121` = 1,1,1 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonMCVValue` | — | `rulesmd.ini:122` = 1,1,1 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonAPCValue` | — | `rulesmd.ini:123` = 1,1,1 | 默认 `?`；General/AIIonCannon | — | R+M |
| `AIIonCannonBaseDefenseValue` | — | `rulesmd.ini:124` = 35,35,35 | 默认 `?`；General/AIIonCannon | — | R+M |
| `LightningDeferment` | read_int | `rulesmd.ini:130` = 250 | 默认 `0`；General | — | R+E+M |
| `LightningDamage` | read_int | `rulesmd.ini:131` = 250 | 默认 `0`；General | — | R+E+M |
| `LightningStormDuration` | read_int | `rulesmd.ini:132` = 180 | 默认 `0`；General | — | R+E+M |
| `LightningWarhead` | — | `rulesmd.ini:133` = IonWH | 默认 `null`；General | — | R+M |
| `LightningHitDelay` | read_int | `rulesmd.ini:134` = 10 | 默认 `0`；General | — | R+E+M |
| `LightningScatterDelay` | read_int | `rulesmd.ini:135` = 5 | 默认 `0`；General | — | R+E+M |
| `LightningCellSpread` | read_int | `rulesmd.ini:136` = 10 | 默认 `0`；General | — | R+E+M |
| `LightningSeparation` | read_int | `rulesmd.ini:137` = 3 | 默认 `0`；General | — | R+E+M |
| `IonStorms` | — | `rulesmd.ini:138` = no | 默认 `yes`；SpecialFlags/General | — | R+M |
| `ForceShieldRadius` | read_int | `rulesmd.ini:141` = 4 | 默认 `0`；General | — | R+E+M |
| `ForceShieldDuration` | read_int | `rulesmd.ini:142` = 500 | 默认 `0`；General | — | R+E+M |
| `ForceShieldBlackoutDuration` | read_int | `rulesmd.ini:143` = 1000 | 默认 `0`；General | — | R+E+M |
| `ForceShieldPlayFadeSoundTime` | read_int | `rulesmd.ini:144` = 75 | 默认 `50`；General | — | R+E+M |
| `MutateExplosion` | read_bool | `rulesmd.ini:146` = yes | 默认 `no`；General | — | R+E+M |
| `PrismType` | — | `rulesmd.ini:149` = ATESLA | 默认 `none`；General | — | R+M |
| `PrismSupportModifier` | read_double | `rulesmd.ini:150` = 150% | 默认 `100.0 (broken, see be...`；General | — | R+E+M |
| `PrismSupportMax` | read_int | `rulesmd.ini:151` = 8 | 默认 `0`；General | — | R+E+M |
| `PrismSupportDelay` | read_int | `rulesmd.ini:152` = 45 | 默认 `0`；General | — | R+E+M |
| `PrismSupportDuration` | read_int | `rulesmd.ini:153` = 15 | 默认 `0`；General | — | R+E+M |
| `PrismSupportHeight` | — | `rulesmd.ini:154` = 420 | 默认 `0`；General | — | R+M |
| `V3RocketPauseFrames` | — | `rulesmd.ini:157` = 0 | — | — | R+? |
| `V3RocketTiltFrames` | — | `rulesmd.ini:158` = 60 | — | — | R+? |
| `V3RocketPitchInitial` | — | `rulesmd.ini:159` = 0.21 | — | — | R+? |
| `V3RocketPitchFinal` | — | `rulesmd.ini:160` = 0.5 | — | — | R+? |
| `V3RocketTurnRate` | — | `rulesmd.ini:161` = 0.05 | — | — | R+? |
| `V3RocketRaiseRate` | — | `rulesmd.ini:162` = 1 | — | — | R+? |
| `V3RocketAcceleration` | — | `rulesmd.ini:163` = 0.4 | — | — | R+? |
| `V3RocketAltitude` | — | `rulesmd.ini:164` = 768 | — | — | R+? |
| `V3RocketDamage` | — | `rulesmd.ini:165` = 200 | — | — | R+? |
| `V3RocketEliteDamage` | — | `rulesmd.ini:166` = 400 | — | — | R+? |
| `V3RocketBodyLength` | — | `rulesmd.ini:167` = 256 | — | — | R+? |
| `V3RocketLazyCurve` | — | `rulesmd.ini:168` = yes | — | — | R+? |
| `V3RocketType` | — | `rulesmd.ini:169` = V3ROCKET | — | — | R+? |
| `DMislPauseFrames` | — | `rulesmd.ini:172` = 20 | — | — | R+? |
| `DMislTiltFrames` | — | `rulesmd.ini:173` = 60 | — | — | R+? |
| `DMislPitchInitial` | — | `rulesmd.ini:174` = 0 | — | — | R+? |
| `DMislPitchFinal` | — | `rulesmd.ini:175` = 0.5 | — | — | R+? |
| `DMislTurnRate` | — | `rulesmd.ini:176` = 0.08 | — | — | R+? |
| `DMislRaiseRate` | — | `rulesmd.ini:177` = 1 | — | — | R+? |
| `DMislAcceleration` | — | `rulesmd.ini:178` = 0.8 | — | — | R+? |
| `DMislAltitude` | — | `rulesmd.ini:179` = 768 | — | — | R+? |
| `DMislDamage` | — | `rulesmd.ini:180` = 300 | — | — | R+? |
| `DMislEliteDamage` | — | `rulesmd.ini:181` = 600 | — | — | R+? |
| `DMislBodyLength` | — | `rulesmd.ini:182` = 128 | — | — | R+? |
| `DMislLazyCurve` | — | `rulesmd.ini:183` = no | — | — | R+? |
| `DMislType` | — | `rulesmd.ini:184` = DMISL | — | — | R+? |
| `CMislPauseFrames` | — | `rulesmd.ini:187` = 20 | — | — | R+? |
| `CMislTiltFrames` | — | `rulesmd.ini:188` = 100 | — | — | R+? |
| `CMislPitchInitial` | — | `rulesmd.ini:189` = 1 | — | — | R+? |
| `CMislPitchFinal` | — | `rulesmd.ini:190` = 1.0 | — | — | R+? |
| `CMislTurnRate` | — | `rulesmd.ini:191` = 0.10 | — | — | R+? |
| `CMislRaiseRate` | — | `rulesmd.ini:192` = 1 | — | — | R+? |
| `CMislAcceleration` | — | `rulesmd.ini:193` = 1.0 | — | — | R+? |
| `CMislAltitude` | — | `rulesmd.ini:194` = 768 | — | — | R+? |
| `CMislDamage` | — | `rulesmd.ini:195` = 200 | — | — | R+? |
| `CMislEliteDamage` | — | `rulesmd.ini:196` = 250 | — | — | R+? |
| `CMislBodyLength` | — | `rulesmd.ini:197` = 128 | — | — | R+? |
| `CMislLazyCurve` | — | `rulesmd.ini:198` = no | — | — | R+? |
| `CMislType` | — | `rulesmd.ini:199` = CMISL | — | — | R+? |
| `ParadropRadius` | read_int | `rulesmd.ini:202` = 1024 | 默认 `0`；General | — | R+E+M |
| `FogOfWar` | — | `rulesmd.ini:205` = no | 默认 `no`；SpecialFlags/MultiplayerDialogSettings | — | R+M |
| `Visceroids` | — | `rulesmd.ini:206` = no | SpecialFlags | — | R+M |
| `Meteorites` | — | `rulesmd.ini:207` = no | SpecialFlags | — | R+M |
| `CrewEscape` | read_double | `rulesmd.ini:208` = 50% | 默认 `0%`；General | — | R+E+M |
| `CameraRange` | — | `rulesmd.ini:209` = 9 | General | — | R+M |
| `FineDiffControl` | — | `rulesmd.ini:210` = no | General | — | R+M |
| `Pilot` | — | `rulesmd.ini:211` = E1 | General | — | R+M |
| `AlliedCrew` | — | `rulesmd.ini:212` = E1 | General | — | R+M |
| `SovietCrew` | — | `rulesmd.ini:213` = E2 | General | — | R+M |
| `ThirdCrew` | — | `rulesmd.ini:214` = INIT | General | — | R+M |
| `Technician` | — | `rulesmd.ini:215` = CTECH | 默认 `none`；General | — | R+M |
| `Engineer` | read_bool | `rulesmd.ini:216` = ENGINEER | 默认 `none`；General | — | R+E+M |
| `PParatrooper` | — | `rulesmd.ini:217` = E1 | — | — | R+? |
| `ChronoDelay` | read_int | `rulesmd.ini:221` = 60 | 默认 `60`；General | — | R+E+M |
| `ChronoReinfDelay` | read_int | `rulesmd.ini:222` = 180 | 默认 `180 ;60`；General | — | R+E+M |
| `ChronoDistanceFactor` | read_int | `rulesmd.ini:223` = 48 | 默认 `32`；General | — | R+E+M |
| `ChronoTrigger` | read_bool | `rulesmd.ini:224` = yes | 默认 `yes`；General | — | R+E+M |
| `ChronoMinimumDelay` | read_int | `rulesmd.ini:225` = 16 | 默认 `0`；General | — | R+E+M |
| `ChronoRangeMinimum` | read_int | `rulesmd.ini:227` = 0 | 默认 `0`；General | — | R+E+M |
| `AmerParaDropInf` | — | `rulesmd.ini:241` = E1 | — | — | R+? |
| `AmerParaDropNum` | read_ares_int_list | `rulesmd.ini:242` = 8 | — | — | R+E+? |
| `AllyParaDropInf` | — | `rulesmd.ini:244` = E1 | — | — | R+? |
| `AllyParaDropNum` | — | `rulesmd.ini:245` = 6 | — | — | R+? |
| `SovParaDropInf` | — | `rulesmd.ini:247` = E2 | — | — | R+? |
| `SovParaDropNum` | — | `rulesmd.ini:248` = 9 | — | — | R+? |
| `YuriParaDropInf` | — | `rulesmd.ini:250` = INIT | — | — | R+? |
| `YuriParaDropNum` | — | `rulesmd.ini:251` = 6 | — | — | R+? |
| `AnimToInfantry` | — | `rulesmd.ini:258` = BRUTE | 默认 ``；General | — | R+M |
| `SecretInfantry` | — | `rulesmd.ini:263` = SNIPE,TERROR,DESO,YURI | General | — | R+M |
| `SecretUnits` | — | `rulesmd.ini:265` = TNKD,TTNK,DTRUCK | 默认 `none`；General | — | R+M |
| `SecretBuildings` | — | `rulesmd.ini:267` = GTGCAN | 默认 ``；General | — | R+M |
| `AlliedDisguise` | — | `rulesmd.ini:274` = E1 | 默认 `null`；General | — | R+M |
| `SovietDisguise` | — | `rulesmd.ini:275` = E2 | 默认 `none`；General | — | R+M |
| `ThirdDisguise` | — | `rulesmd.ini:276` = INIT | 默认 `null`；General | — | R+M |
| `SpyPowerBlackout` | read_int | `rulesmd.ini:277` = 1000 | 已收录 | — | R+E+M |
| `SpyMoneyStealPercent` | read_double_to_float | `rulesmd.ini:278` = .5 | 默认 `5%`；General | — | R+E+M |
| `AttackCursorOnDisguise` | read_bool | `rulesmd.ini:281` = yes | 默认 `no`；General | — | R+E+M |
| `DefaultMirageDisguises` | — | `rulesmd.ini:285` = TREE01,TREE02,TREE03,TREE04 | 默认 `none`；General/VehicleTypes | — | R+M |
| `InfantryBlinkDisguiseTime` | read_int | `rulesmd.ini:286` = 20 | 默认 `20`；general | — | R+E+M |
| `MaximumCheerRate` | read_int | `rulesmd.ini:288` = 300 | 默认 `300`；General | — | R+E+M |
| `AISafeDistance` | read_int | `rulesmd.ini:291` = 20 | General | — | R+E+M |
| `AIMinorSuperReadyPercent` | read_double_to_float | `rulesmd.ini:292` = .7 | 默认 `0.8`；General | — | R+E+M |
| `HarvesterTooFarDistance` | read_int | `rulesmd.ini:293` = 5 | 已收录 | — | R+E+M |
| `ChronoHarvTooFarDistance` | read_int | `rulesmd.ini:294` = 50 | — | — | R+E+? |
| `AlliedBaseDefenseCounts` | — | `rulesmd.ini:295` = 25,20,6 | General | — | R+M |
| `SovietBaseDefenseCounts` | — | `rulesmd.ini:296` = 25,22,6 | General | — | R+M |
| `ThirdBaseDefenseCounts` | — | `rulesmd.ini:297` = 25,22,6 | General | — | R+M |
| `AIPickWallDefensePercent` | read_int_list | `rulesmd.ini:298` = 50,25,10 | General | — | R+E+M |
| `AIRestrictReplaceTime` | read_int | `rulesmd.ini:299` = 400 | General | — | R+E+M |
| `ThreatPerOccupant` | read_int | `rulesmd.ini:300` = 10 | 已收录 | — | R+E+M |
| `ApproachTargetResetMultiplier` | read_int | `rulesmd.ini:301` = 1.5 | 默认 `1`；General | — | R+E+M |
| `CampaignMoneyDeltaEasy` | read_int | `rulesmd.ini:302` = 0 | 默认 `0`；General | — | R+E+M |
| `CampaignMoneyDeltaHard` | read_int | `rulesmd.ini:303` = 0 | 默认 `0`；General | — | R+E+M |
| `GuardAreaTargetingDelay` | read_int | `rulesmd.ini:304` = 36 | 默认 `36`；General | — | R+E+M |
| `NormalTargetingDelay` | read_int | `rulesmd.ini:305` = 27 | 默认 `27`；General | — | R+E+M |
| `AINavalYardAdjacency` | read_int | `rulesmd.ini:306` = 20 | General | — | R+E+M |
| `DisabledDisguiseDetectionPercent` | read_int_list | `rulesmd.ini:307` = 15,5,2 | 已收录 | — | R+E+M |
| `AIAutoDeployFrameDelay` | read_int_list | `rulesmd.ini:308` = 15,25,100 | General | — | R+E+M |
| `MaximumBuildingPlacementFailures` | read_int | `rulesmd.ini:309` = 3 | 默认 `3`；General | — | R+E+M |
| `TiberiumShortScan` | read_range | `rulesmd.ini:311` = 6 | 默认 `6 (1536 leptons)`；General | — | R+E+M |
| `TiberiumLongScan` | read_range | `rulesmd.ini:312` = 48 | 已收录 | — | R+E+M |
| `SlaveMinerShortScan` | read_range | `rulesmd.ini:313` = 8 | 默认 `8`；General | — | R+E+M |
| `SlaveMinerSlaveScan` | read_range | `rulesmd.ini:314` = 14 | 默认 `14`；General | — | R+E+M |
| `SlaveMinerLongScan` | read_range | `rulesmd.ini:315` = 48 | 默认 `48`；General | — | R+E+M |
| `SlaveMinerScanCorrection` | read_range | `rulesmd.ini:316` = 3 | 默认 `3`；General | — | R+E+M |
| `SlaveMinerKickFrameDelay` | read_int | `rulesmd.ini:317` = 150 | 默认 `150`；General | — | R+E+M |
| `AISuperDefenseProbability` | read_int_list | `rulesmd.ini:320` = 90,50,10 | General | — | R+E+M |
| `AISuperDefenseFrames` | read_int | `rulesmd.ini:321` = 50 | General | — | R+E+M |
| `AISuperDefenseDistance` | read_range | `rulesmd.ini:322` = 12 | General | — | R+E+M |
| `AICaptureNormal` | — | `rulesmd.ini:327` = 75,5,5,15 | General | — | R+M |
| `AICaptureWounded` | — | `rulesmd.ini:328` = 15,40,40,5 | General | — | R+M |
| `AICaptureLowPower` | — | `rulesmd.ini:329` = 15,5,75,5 | General | — | R+M |
| `AICaptureLowMoney` | — | `rulesmd.ini:330` = 15,75,5,5 | General | — | R+M |
| `AICaptureLowMoneyMark` | read_int | `rulesmd.ini:333` = 2000 | General | — | R+E+M |
| `AICaptureWoundedMark` | read_float | `rulesmd.ini:334` = .25 | General | — | R+E+M |
| `PurifierBonus` | read_double_to_float | `rulesmd.ini:340` = .25 | 默认 `25%`；General | — | R+E+M |
| `DropPodWeapon` | — | `rulesmd.ini:343` = Vulcan2 | 默认 `none`；General | — | R+M |
| `DropPodHeight` | read_int | `rulesmd.ini:344` = 2000 | 已收录 | — | R+E+M |
| `DropPodSpeed` | read_int | `rulesmd.ini:345` = 75 | 默认 `40`；General | — | R+E+M |
| `DropPodAngle` | read_double_bits | `rulesmd.ini:346` = 0.79 | 已收录 | — | R+E+M |
| `HoverHeight` | read_int | `rulesmd.ini:349` = 120 | 已收录 | — | R+E+M |
| `HoverDampen` | read_double_bits | `rulesmd.ini:350` = 40% | 已收录 | — | R+E+M |
| `HoverBob` | read_double_bits | `rulesmd.ini:351` = .04 | 已收录 | — | R+E+M |
| `HoverBoost` | read_double_bits | `rulesmd.ini:352` = 150% | 已收录 | — | R+E+M |
| `HoverAcceleration` | read_double_bits | `rulesmd.ini:353` = .02 | 已收录 | — | R+E+M |
| `HoverBrake` | read_double_bits | `rulesmd.ini:354` = .03 | 已收录 | — | R+E+M |
| `BalloonHoverHeight` | — | `rulesmd.ini:357` = 1000 | — | — | R+? |
| `BalloonHoverDampen` | — | `rulesmd.ini:358` = 20% | — | — | R+? |
| `BalloonHoverBob` | — | `rulesmd.ini:359` = 1.2 | — | — | R+? |
| `BalloonHoverBoost` | — | `rulesmd.ini:360` = 150% | — | — | R+? |
| `BalloonHoverAcceleration` | — | `rulesmd.ini:361` = .04 | — | — | R+? |
| `BalloonHoverBrake` | — | `rulesmd.ini:362` = .03 | — | — | R+? |
| `TunnelSpeed` | read_double | `rulesmd.ini:365` = 1 | General | — | R+E+M |
| `MultipleFactory` | read_double_to_float | `rulesmd.ini:368` = 0.8 | 默认 `1.0`；General | — | R+E+M |
| `MinLowPowerProductionSpeed` | read_double_to_float | `rulesmd.ini:369` = .5 | 已收录 | — | R+E+M |
| `MaxLowPowerProductionSpeed` | read_double_to_float | `rulesmd.ini:370` = .8 | 已收录 | — | R+E+M |
| `LowPowerPenaltyModifier` | read_double_to_float | `rulesmd.ini:371` = 1 | 已收录 | — | R+E+M |
| `GDIGateOne` | — | `rulesmd.ini:374` = GADUMY | 已收录 | — | R+M |
| `GDIGateTwo` | — | `rulesmd.ini:375` = GADUMY | 已收录 | — | R+M |
| `WallTower` | — | `rulesmd.ini:376` = GADUMY | 默认 `none`；BuildingTypes | — | R+M |
| `Shipyard` | — | `rulesmd.ini:377` = GAYARD,NAYARD,YAYARD | 已收录 | — | R+M |
| `NodGateOne` | — | `rulesmd.ini:378` = GADUMY | — | — | R+? |
| `NodGateTwo` | — | `rulesmd.ini:379` = GADUMY | — | — | R+? |
| `NodRegularPower` | — | `rulesmd.ini:380` = NAPOWR | 默认 `none`；General | — | R+M |
| `NodAdvancedPower` | — | `rulesmd.ini:381` = NANRCT | 默认 `none`；General | — | R+M |
| `GDIPowerPlant` | — | `rulesmd.ini:382` = GAPOWR | 默认 `none`；General | — | R+M |
| `ThirdPowerPlant` | — | `rulesmd.ini:383` = YAPOWR | 默认 `none`；General | — | R+M |
| `RepairBay` | — | `rulesmd.ini:389` = GADEPT,NADEPT,CAOUTP | 已收录 | — | R+M |
| `BaseUnit` | — | `rulesmd.ini:390` = AMCV,SMCV,PCV | 默认 `blank`；General | — | R+M |
| `HarvesterUnit` | — | `rulesmd.ini:393` = HARV,CMIN | 已收录 | — | R+M |
| `PadAircraft` | — | `rulesmd.ini:395` = ORCA,BEAG | General | — | R+M |
| `TreeStrength` | read_int | `rulesmd.ini:398` = 200 | 默认 `25`；General | — | R+E+M |
| `WindDirection` | read_int | `rulesmd.ini:399` = 1 | General | — | R+E+M |
| `TrackedUphill` | read_double_bits | `rulesmd.ini:401` = 1.0 | 默认 `1.0`；General | — | R+E+M |
| `TrackedDownhill` | read_double_bits | `rulesmd.ini:402` = 1.2 | 默认 `1.0`；General | — | R+E+M |
| `WheeledUphill` | read_double_bits | `rulesmd.ini:403` = 1.0 | 默认 `1.0`；General | — | R+E+M |
| `WheeledDownhill` | read_double_bits | `rulesmd.ini:404` = 1.2 | 默认 `1.0`；General | — | R+E+M |
| `LeptonsPerSightIncrease` | read_int | `rulesmd.ini:405` = 2000 | General | — | R+E+M |
| `LeptonsPerFireIncrease` | — | `rulesmd.ini:406` = 2000 | General | — | R+M |
| `AttackingAircraftSightRange` | read_int | `rulesmd.ini:407` = 2 | General | — | R+E+M |
| `BlendedFog` | — | `rulesmd.ini:408` = yes | 默认 `no`；general | — | R+M |
| `CliffBackImpassability` | read_int | `rulesmd.ini:409` = 2 | General | — | R+E+M |
| `IceCrackingWeight` | read_double | `rulesmd.ini:410` = 50.0 | 默认 `?`；General | — | R+E+M |
| `IceBreakingWeight` | read_double | `rulesmd.ini:411` = 50.0 | 默认 `?`；General | — | R+E+M |
| `ShipSinkingWeight` | read_double | `rulesmd.ini:412` = 3.0 | 默认 `3`；General | — | R+E+M |
| `CloakingStages` | read_int | `rulesmd.ini:413` = 9 | 默认 `1`；General | — | R+E+M |
| `TiberiumTransmogrify` | read_ares_nullable_int, read_int | `rulesmd.ini:414` = 40 | 默认 `for , for TechnoTypes.`；General/Technos | — | R+E+M |
| `TreeFlammability` | read_double_bits | `rulesmd.ini:415` = 0.0 | 默认 `0.1 (10%)`；General | — | R+E+M |
| `CraterLevel` | read_int | `rulesmd.ini:416` = 1 | 默认 `4`；General | — | R+E+M |
| `BridgeVoxelMax` | read_int | `rulesmd.ini:419` = 3 | General | — | R+E+M |
| `WallBuildSpeedCoefficient` | read_double_bits | `rulesmd.ini:420` = 3.0 | 默认 `0.0`；General | — | R+E+M |
| `AllowShroudedSubteranneanMoves` | read_bool | `rulesmd.ini:421` = true | 默认 `true`；General | — | R+E+M |
| `AircraftFogReveal` | — | `rulesmd.ini:422` = 6 | General | — | R+M |
| `MaximumQueuedObjects` | read_int | `rulesmd.ini:423` = 29 | 默认 `0`；General | — | R+E+M |
| `MaxWaypointPathLength` | read_int | `rulesmd.ini:424` = 15 | 默认 `15`；General | — | R+E+M |
| `ChargeToDrainRatio` | read_double_bits | `rulesmd.ini:427` = .333 | 默认 `0.333...`；General | — | R+E+M |
| `DamageToFirestormDamageCoefficient` | read_ares_double_bits | `rulesmd.ini:428` = .1 | 默认 `in , in Ares.`；General | — | R+E+M |
| `VeinholeGrowthRate` | — | `rulesmd.ini:432` = 300 | 已收录 | — | R+M |
| `VeinholeShrinkRate` | — | `rulesmd.ini:433` = 100 | 已收录 | — | R+M |
| `MaxVeinholeGrowth` | — | `rulesmd.ini:434` = 2000 | 已收录 | — | R+M |
| `VeinDamage` | — | `rulesmd.ini:435` = 0 | 已收录 | — | R+M |
| `VeinholeTypeClass` | — | `rulesmd.ini:436` = VEINTREE | 已收录 | — | R+M |
| `AITriggerSuccessWeightDelta` | read_double_bits | `rulesmd.ini:440` = 20 | General | — | R+E+M |
| `AITriggerFailureWeightDelta` | read_double_bits | `rulesmd.ini:441` = -50 | General | — | R+E+M |
| `AITriggerTrackRecordCoefficient` | read_double_bits | `rulesmd.ini:442` = 1 | General | — | R+E+M |
| `SpotlightSpeed` | read_double_bits | `rulesmd.ini:445` = .015 | 默认 `?`；General | — | R+E+M |
| `SpotlightMovementRadius` | read_int | `rulesmd.ini:446` = 2000 | 默认 `?`；General | — | R+E+M |
| `SpotlightLocationRadius` | read_int | `rulesmd.ini:447` = 1000 | 默认 `?`；General | — | R+E+M |
| `SpotlightAcceleration` | read_double_bits | `rulesmd.ini:448` = .0025 | 默认 `?`；General | — | R+E+M |
| `SpotlightAngle` | read_double_bits | `rulesmd.ini:449` = .5 | 默认 `?`；General | — | R+E+M |
| `RadarEventSuppressionDistances` | — | `rulesmd.ini:462` = 8, 8, 8, 8, 8, 6 | General | — | R+M |
| `RadarEventVisibilityDurations` | — | `rulesmd.ini:463` = 200,200,200,200,200,200 | General | — | R+M |
| `RadarEventDurations` | — | `rulesmd.ini:464` = 400,400,400,400,400,400 | General | — | R+M |
| `FlashFrameTime` | read_int | `rulesmd.ini:465` = 7 | 已收录 | — | R+E+M |
| `RadarCombatFlashTime` | read_int | `rulesmd.ini:466` = 49 | 已收录 | — | R+E+M |
| `RadarEventMinRadius` | read_int | `rulesmd.ini:467` = 8 | 默认 `5`；General | — | R+E+M |
| `RadarEventSpeed` | read_double_to_float | `rulesmd.ini:468` = 1.2 | 默认 `1.0`；General | — | R+E+M |
| `RadarEventRotationSpeed` | read_double_to_float | `rulesmd.ini:469` = .05 | 默认 `0.1`；General | — | R+E+M |
| `RadarEventColorSpeed` | read_double_to_float | `rulesmd.ini:470` = .1 | 默认 `0.05`；General | — | R+E+M |
| `RevealTriggerRadius` | read_int | `rulesmd.ini:472` = 9 | 默认 `0`；General | — | R+E+M |
| `ExplosiveVoxelDebris` | — | `rulesmd.ini:475` = GASTANK,PIECE | 默认 `null`；General | — | R+M |
| `TireVoxelDebris` | — | `rulesmd.ini:476` = TIRE | 默认 `null`；General | — | R+M |
| `ScrapVoxelDebris` | — | `rulesmd.ini:477` = PIECE | 默认 `null`；General | — | R+M |
| `OKBuildingSmokeSystem` | — | `rulesmd.ini:478` = SmokeStackSys | General | — | R+M |
| `DamagedBuildingSmokeSystem` | — | `rulesmd.ini:479` = SmallSmokeSys | BuildingTypes | — | R+M |
| `DamagedUnitSmokeSystem` | — | `rulesmd.ini:480` = VSSmokeSys | General | — | R+M |
| `DebrisSmokeSystem` | — | `rulesmd.ini:481` = VSSmokeSys | General | — | R+M |
| `PrerequisitePower` | — | `rulesmd.ini:484` = GAPOWR,NAPOWR,NANRCT,YAPOWR | 默认 `null`；General | — | R+M |
| `PrerequisiteFactory` | — | `rulesmd.ini:485` = GAWEAP,NAWEAP,YAWEAP | 默认 `none`；General | — | R+M |
| `PrerequisiteBarracks` | — | `rulesmd.ini:486` = NAHAND,GAPILE,YABRCK | 默认 `none`；General | — | R+M |
| `PrerequisiteRadar` | — | `rulesmd.ini:487` = GAAIRC,NARADR,AMRADR,NAPSIS | 默认 `null`；General | — | R+M |
| `PrerequisiteTech` | — | `rulesmd.ini:488` = GATECH,NATECH,YATECH | 默认 `null`；General | — | R+M |
| `PrerequisiteProc` | — | `rulesmd.ini:489` = GAREFN,NAREFN,YAREFN | 默认 `null`；General | — | R+M |
| `PrerequisiteProcAlternate` | — | `rulesmd.ini:490` = SMIN | General | — | R+M |
| `HunterSeekerDetonateProximity` | — | `rulesmd.ini:493` = 150 | 默认 `0`；General | — | R+M |
| `HunterSeekerDescendProximity` | — | `rulesmd.ini:494` = 700 | 默认 `0`；General | — | R+M |
| `HunterSeekerAscentSpeed` | — | `rulesmd.ini:495` = 40 | 默认 `0`；General | — | R+M |
| `HunterSeekerDescentSpeed` | — | `rulesmd.ini:496` = 50 | 默认 `0`；General | — | R+M |
| `HunterSeekerEmergeSpeed` | — | `rulesmd.ini:497` = 6 | 默认 `0`；General | — | R+M |
| `MyEffectivenessCoefficientDefault` | — | `rulesmd.ini:500` = 200 | 已收录 | — | R+M |
| `TargetEffectivenessCoefficientDefault` | — | `rulesmd.ini:501` = -200 | 已收录 | — | R+M |
| `TargetSpecialThreatCoefficientDefault` | — | `rulesmd.ini:502` = 200 | 已收录 | — | R+M |
| `TargetStrengthCoefficientDefault` | — | `rulesmd.ini:503` = -200 | 已收录 | — | R+M |
| `TargetDistanceCoefficientDefault` | — | `rulesmd.ini:504` = -10 | General | — | R+M |
| `DumbMyEffectivenessCoefficient` | read_double | `rulesmd.ini:507` = 200 | 默认 `0`；General | — | R+E+M |
| `DumbTargetEffectivenessCoefficient` | read_double | `rulesmd.ini:508` = 200 | 默认 `0`；General | — | R+E+M |
| `DumbTargetSpecialThreatCoefficient` | read_double | `rulesmd.ini:509` = 200 | 默认 `0`；General | — | R+E+M |
| `DumbTargetStrengthCoefficient` | read_double | `rulesmd.ini:510` = 200 | 默认 `0`；General | — | R+E+M |
| `DumbTargetDistanceCoefficient` | read_double | `rulesmd.ini:511` = -1 | 默认 `0`；General | — | R+E+M |
| `EnemyHouseThreatBonus` | read_double | `rulesmd.ini:513` = 400 | 已收录 | — | R+E+M |
| `DamageFireTypes` | — | `rulesmd.ini:519` = FIRE01,FIRE02,FIRE03 | 默认 `null` | — | R+M |
| `OreTwinkle` | — | `rulesmd.ini:520` = TWNK1 | 默认 `null` | — | R+M |
| `BarrelExplode` | — | `rulesmd.ini:521` = EXPLOLRG | 默认 `none` | — | R+M |
| `BarrelDebris` | — | `rulesmd.ini:522` = GASTANK,PIECE | 默认 `none` | — | R+M |
| `BarrelParticle` | — | `rulesmd.ini:523` = SmallGreySSys | 默认 `None` | — | R+M |
| `NukeTakeOff` | — | `rulesmd.ini:524` = NUKETO | 默认 `none` | — | R+M |
| `Wake` | — | `rulesmd.ini:525` = WAKE1 | 默认 `none`；General/InfantryTypes/VehicleTypes/... | — | R+M |
| `Droppod` | — | `rulesmd.ini:526` = DROPPOD,DROPPOD2 | TeamTypes | — | R+M |
| `DeadBodies` | — | `rulesmd.ini:527` = DEATH_A,DEATH_B,DEATH_C,DEATH... | General | — | R+M |
| `MetallicDebris` | — | `rulesmd.ini:528` = DBRIS1LG,DBRIS2LG,DBRIS3LG,DB... | 默认 `null`；General | — | R+M |
| `BridgeExplosions` | — | `rulesmd.ini:529` = TWLT026,TWLT036,TWLT050,TWLT070 | 默认 `null`；General | — | R+M |
| `IonBlast` | — | `rulesmd.ini:530` = RING1 | 默认 `null`；General | — | R+M |
| `IonBeam` | — | `rulesmd.ini:531` = IONBEAM | 默认 `null`；General | — | R+M |
| `WeatherConClouds` | — | `rulesmd.ini:532` = WCCLOUD1,WCCLOUD2,WCCLOUD3 | 默认 `null`；General | — | R+M |
| `WeatherConBolts` | — | `rulesmd.ini:533` = WCLBOLT1,WCLBOLT2,WCLBOLT3 | 默认 `null`；General | — | R+M |
| `WeatherConBoltExplosion` | — | `rulesmd.ini:534` = EXPLOLB | 默认 `null`；General | — | R+M |
| `DominatorWarhead` | — | `rulesmd.ini:537` = DominatorWH | 默认 `null`；General | — | R+M |
| `DominatorDamage` | read_int | `rulesmd.ini:538` = 1000 | 默认 `1000`；General | — | R+E+M |
| `DominatorCaptureRange` | read_int | `rulesmd.ini:539` = 1 | 默认 `0`；General | — | R+E+M |
| `DominatorFirstAnim` | — | `rulesmd.ini:540` = PDFXCLD | 默认 `null`；General | — | R+M |
| `DominatorSecondAnim` | — | `rulesmd.ini:541` = PDFXLOC | 默认 `null`；General | — | R+M |
| `DominatorFireAtPercentage` | read_int | `rulesmd.ini:542` = 20 | 默认 `null`；General | — | R+E+M |
| `ChronoPlacement` | — | `rulesmd.ini:544` = CHRONOAR | 默认 `none`；General | — | R+M |
| `ChronoBeam` | — | `rulesmd.ini:545` = CHRONOBM | 默认 `none`；General | — | R+M |
| `ChronoBlast` | — | `rulesmd.ini:546` = CHRONOFD | 默认 `none`；General | — | R+M |
| `ChronoBlastDest` | — | `rulesmd.ini:547` = CHRONOTG | 默认 `none`；General | — | R+M |
| `WarpIn` | — | `rulesmd.ini:548` = WARPIN | 默认 `none`；General | — | R+M |
| `WarpOut` | — | `rulesmd.ini:549` = WARPOUT | 默认 `none`；General | — | R+M |
| `WarpAway` | — | `rulesmd.ini:550` = WARPAWAY | 默认 `null`；General | — | R+M |
| `IronCurtainInvokeAnim` | — | `rulesmd.ini:551` = IRONBLST | 默认 `null`；General | — | R+M |
| `ForceShieldInvokeAnim` | — | `rulesmd.ini:552` = FORCSHLD | 默认 `null`；General | — | R+M |
| `WeaponNullifyAnim` | — | `rulesmd.ini:553` = IRONFX | 默认 `null`；General | — | R+M |
| `ChronoSparkle1` | — | `rulesmd.ini:554` = CHRONOSK | 默认 `none`；General | — | R+M |
| `InfantryExplode` | — | `rulesmd.ini:555` = S_BANG34 | 默认 `null`；General | — | R+M |
| `FlamingInfantry` | — | `rulesmd.ini:556` = FLAMEGUY | 默认 `null`；General | — | R+M |
| `InfantryHeadPop` | — | `rulesmd.ini:557` = YURIDIE | 默认 `null`；General | — | R+M |
| `InfantryNuked` | — | `rulesmd.ini:558` = NUKEDIE | 默认 `null`；General | — | R+M |
| `InfantryVirus` | — | `rulesmd.ini:559` = VIRUSD | 默认 `null`；General | — | R+M |
| `InfantryBrute` | — | `rulesmd.ini:560` = BRUTDIE | 默认 `null`；General | — | R+M |
| `InfantryMutate` | — | `rulesmd.ini:561` = GENDEATH | 默认 `null`；General | — | R+M |
| `Behind` | — | `rulesmd.ini:562` = BEHIND | 默认 `null`；General | — | R+M |
| `MoveFlash` | — | `rulesmd.ini:563` = RING | 默认 `null`；General | — | R+M |
| `Parachute` | — | `rulesmd.ini:564` = PARACH | 默认 `null`；General/AudioVisual | — | R+M |
| `BombParachute` | — | `rulesmd.ini:565` = PARABOMB | 默认 `null`；General | — | R+M |
| `DropZoneAnim` | — | `rulesmd.ini:566` = BEACON | 默认 `null`；AudioVisual | — | R+M |
| `EMPulseSparkles` | — | `rulesmd.ini:567` = EMP_FX01 | 默认 `null`；General | — | R+M |

## [CombatDamage]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AmmoCrateDamage` | read_int | `rulesmd.ini:801` = 200 | 默认 `0`；CombatDamage | — | R+E+M |
| `IonCannonDamage` | read_int | `rulesmd.ini:802` = 751 | 默认 `0`；CombatDamage | — | R+E+M |
| `HarvesterImmune` | — | `rulesmd.ini:803` = no | SpecialFlags | — | R+M |
| `DestroyableBridges` | — | `rulesmd.ini:804` = yes | SpecialFlags | — | R+M |
| `TiberiumExplosive` | read_bool | `rulesmd.ini:805` = no | 默认 `no`；CombatDamage/SpecialFlags | — | R+E+M |
| `Scorches` | — | `rulesmd.ini:806` = BURN01,BURN02,BURN03,BURN04 | CombatDamage | — | R+M |
| `Scorches1` | — | `rulesmd.ini:807` = BURN05,BURN06,BURN07 | — | — | R+? |
| `Scorches2` | — | `rulesmd.ini:808` = BURN08,BURN09,BURN10 | — | — | R+? |
| `Scorches3` | — | `rulesmd.ini:809` = BURN11,BURN12,BURN13 | — | — | R+? |
| `Scorches4` | — | `rulesmd.ini:810` = BURN14,BURN15,BURN16 | — | — | R+? |
| `TiberiumExplosionDamage` | read_int | `rulesmd.ini:811` = 0 | 默认 `100`；CombatDamage | — | R+E+M |
| `TiberiumStrength` | — | `rulesmd.ini:812` = -1 | 默认 `10`；CombatDamage | — | R+M |
| `Craters` | — | `rulesmd.ini:813` = CR1,CR2,CR3,CR4,CR5,CR6 | CombatDamage | — | R+M |
| `AtomDamage` | — | `rulesmd.ini:814` = 1000 | 默认 `0 ?`；General/CombatDamage | — | R+M |
| `BallisticScatter` | read_range | `rulesmd.ini:815` = 1.0 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `BridgeStrength` | read_int | `rulesmd.ini:816` = 1500 | 默认 `0 ?`；CombatDamage | — | R+E+M |
| `C4Delay` | read_double | `rulesmd.ini:817` = .03 | 默认 `0 ?`；General/CombatDamage | — | R+E+M |
| `C4Warhead` | — | `rulesmd.ini:818` = Super | 默认 `null`；CombatDamage | — | R+M |
| `V3Warhead` | — | `rulesmd.ini:819` = V3WH | — | — | R+? |
| `DMislWarhead` | — | `rulesmd.ini:820` = DMISLWH | — | — | R+? |
| `V3EliteWarhead` | — | `rulesmd.ini:821` = V3EWH | — | — | R+? |
| `DMislEliteWarhead` | — | `rulesmd.ini:822` = DMISLEWH | — | — | R+? |
| `CMislWarhead` | — | `rulesmd.ini:823` = CMISLWH | — | — | R+? |
| `CMislEliteWarhead` | — | `rulesmd.ini:824` = CMISLEWH | — | — | R+? |
| `CrushWarhead` | — | `rulesmd.ini:825` = Crush | 默认 `null`；CombatDamage | — | R+M |
| `IvanWarhead` | read_pointer | `rulesmd.ini:828` = IvanWH | 默认 `null`；CombatDamage | — | R+E+M |
| `IvanDamage` | read_int | `rulesmd.ini:829` = 450 | 默认 `0`；CombatDamage | — | R+E+M |
| `IvanTimedDelay` | read_int | `rulesmd.ini:830` = 450 | 默认 `0`；CombatDamage | — | R+E+M |
| `CanDetonateTimeBomb` | read_bool | `rulesmd.ini:831` = no | 默认 `false`；CombatDamage | — | R+E+M |
| `CanDetonateDeathBomb` | read_bool | `rulesmd.ini:832` = no | 默认 `no`；CombatDamage | — | R+E+M |
| `IvanIconFlickerRate` | read_int | `rulesmd.ini:833` = 8 | 默认 `8 ?`；CombatDamage | — | R+E+M |
| `OccupyDamageMultiplier` | read_float | `rulesmd.ini:836` = 1.2 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `OccupyROFMultiplier` | read_float | `rulesmd.ini:837` = 1.2 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `OccupyWeaponRange` | read_int | `rulesmd.ini:838` = 5 | 默认 `5`；CombatDamage | — | R+E+M |
| `BunkerDamageMultiplier` | read_float | `rulesmd.ini:843` = 1.3 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `BunkerROFMultiplier` | read_float | `rulesmd.ini:844` = 1.3 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `BunkerWeaponRangeBonus` | read_int | `rulesmd.ini:845` = 2 | 默认 `2`；CombatDamage | — | R+E+M |
| `OverloadCount` | — | `rulesmd.ini:848` = 3,6,10,50 | CombatDamage | — | R+M |
| `OverloadDamage` | — | `rulesmd.ini:849` = 0,50,100,500 | 默认 `none`；CombatDamage | — | R+M |
| `OverloadFrames` | — | `rulesmd.ini:850` = 30,60,60,60 | 默认 `none`；CombatDamage | — | R+M |
| `ControlledAnimationType` | — | `rulesmd.ini:851` = MINDANIM | 默认 `none`；CombatDamage | — | R+M |
| `PermaControlledAnimationType` | — | `rulesmd.ini:852` = MINDANIMR | 默认 `none`；CombatDamage | — | R+M |
| `MindControlAttackLineFrames` | read_int | `rulesmd.ini:853` = 20 | 已收录 | — | R+E+M |
| `DrainMoneyFrameDelay` | read_int | `rulesmd.ini:856` = 30 | 默认 `0`；CombatDamage | — | R+E+M |
| `DrainMoneyAmount` | read_int | `rulesmd.ini:857` = 30 | 默认 `0`；CombatDamage | — | R+E+M |
| `DrainAnimationType` | read_pointer | `rulesmd.ini:858` = DISKRAY | 默认 `none`；CombatDamage | — | R+E+M |
| `FallingDamageMultiplier` | read_float | `rulesmd.ini:863` = 1.0 | CombatDamage | — | R+E+M |
| `CurrentStrengthDamage` | read_bool | `rulesmd.ini:864` = yes | 默认 `0`；General | — | R+E+M |
| `OpenToppedRangeBonus` | read_int | `rulesmd.ini:867` = 2 | 默认 `0`；CombatDamage | — | R+E+M |
| `OpenToppedDamageMultiplier` | read_float | `rulesmd.ini:868` = 1.2 | 默认 `1.0`；CombatDamage | — | R+E+M |
| `OpenToppedWarpDistance` | read_int | `rulesmd.ini:869` = 7 | 默认 `1 ?`；CombatDamage | — | R+E+M |
| `DeathWeapon` | — | `rulesmd.ini:871` = DefaultDeathWeapon | 默认 `none for , First is t...`；CombatDamage/Te... | — | R+M |
| `IronCurtainDuration` | read_int | `rulesmd.ini:872` = 750 | 默认 `0`；CombatDamage | — | R+E+M |
| `FirestormWarhead` | — | `rulesmd.ini:873` = FirestormWH | 默认 ``；CombatDamage | — | R+M |
| `IonCannonWarhead` | — | `rulesmd.ini:874` = IonCannonWH | 默认 `none`；CombatDamage | — | R+M |
| `VeinholeWarhead` | — | `rulesmd.ini:875` = VeinholeWH | 默认 `false`；CombatDamage | — | R+M |
| `PsychicRevealRadius` | read_int | `rulesmd.ini:876` = 15 | 默认 `0`；CombatDamage | — | R+E+M |
| `DefaultFirestormExplosionSystem` | — | `rulesmd.ini:879` = FirestormSparkSys | CombatDamage | — | R+M |
| `DefaultLargeGreySmokeSystem` | — | `rulesmd.ini:880` = BigGreySmokeSys | 已收录 | — | R+M |
| `DefaultSmallGreySmokeSystem` | — | `rulesmd.ini:881` = SmallGreySSys | 已收录 | — | R+M |
| `DefaultSparkSystem` | — | `rulesmd.ini:882` = SparkSys | 已收录 | — | R+M |
| `DefaultLargeRedSmokeSystem` | — | `rulesmd.ini:883` = BigGreySmokeSys | 已收录 | — | R+M |
| `DefaultSmallRedSmokeSystem` | — | `rulesmd.ini:884` = SmallGreySSys | 已收录 | — | R+M |
| `DefaultDebrisSmokeSystem` | — | `rulesmd.ini:885` = SmallGreySSys | 已收录 | — | R+M |
| `DefaultFireStreamSystem` | — | `rulesmd.ini:886` = FireStreamSys | 已收录 | — | R+M |
| `DefaultTestParticleSystem` | — | `rulesmd.ini:887` = TestSmokeSys | 已收录 | — | R+M |
| `DefaultRepairParticleSystem` | — | `rulesmd.ini:888` = WeldingSys | 已收录 | — | R+M |
| `Crush` | read_range | `rulesmd.ini:890` = 1.8 | 已收录 | — | R+E+M |
| `ExpSpread` | — | `rulesmd.ini:891` = .7 | 默认 `?`；CombatDamage | — | R+M |
| `FireSupress` | read_range | `rulesmd.ini:892` = 1 | 已收录 | — | R+E+M |
| `FlameDamage` | — | `rulesmd.ini:893` = Fire | 已收录 | — | R+M |
| `FlameDamage2` | — | `rulesmd.ini:894` = Fire2 | 默认 `none`；CombatDamage | — | R+M |
| `HomingScatter` | — | `rulesmd.ini:895` = 2.0 | 默认 `2.0`；CombatDamage | — | R+M |
| `MaxDamage` | read_int | `rulesmd.ini:896` = 10000 | 默认 `1000`；CombatDamage | — | R+E+M |
| `MinDamage` | — | `rulesmd.ini:897` = 1 | 已收录 | — | R+M |
| `PlayerAutoCrush` | — | `rulesmd.ini:898` = no | 已收录 | — | R+M |
| `PlayerReturnFire` | read_bool | `rulesmd.ini:899` = no | 已收录 | — | R+E+M |
| `PlayerScatter` | read_bool | `rulesmd.ini:900` = no | 已收录 | — | R+E+M |
| `SplashList` | — | `rulesmd.ini:902` = H2O_EXP3,H2O_EXP2,H2O_EXP1 | CombatDamage/Warheads | — | R+M |
| `TreeTargeting` | read_bool | `rulesmd.ini:903` = no | 已收录 | — | R+E+M |
| `TurboBoost` | read_bool | `rulesmd.ini:904` = 1.5 | 默认 `1.5`；CombatDamage | — | R+E+M |
| `Incoming` | read_speed | `rulesmd.ini:905` = 10 | 默认 `0`；CombatDamage | — | R+E+M |
| `CollapseChance` | read_int | `rulesmd.ini:908` = 100 | 默认 `100`；CombatDamage | — | R+E+M |
| `BerzerkAllowed` | — | `rulesmd.ini:909` = no | 默认 `no`；CombatDamage | — | R+M |

## [AI]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `BuildConst` | — | `rulesmd.ini:3065` = GACNST,NACNST,YACNST | 已收录 | — | R+M |
| `BuildPower` | — | `rulesmd.ini:3066` = NAPOWR,GAPOWR,YAPOWR | AI | — | R+M |
| `BuildRefinery` | — | `rulesmd.ini:3068` = NAREFN,GAREFN,YAREFN | 已收录 | — | R+M |
| `BuildBarracks` | — | `rulesmd.ini:3069` = NAHAND,GAPILE,YABRCK | 已收录 | — | R+M |
| `BuildTech` | — | `rulesmd.ini:3070` = NATECH,GATECH,YATECH | 已收录 | — | R+M |
| `BuildWeapons` | — | `rulesmd.ini:3071` = GAWEAP,NAWEAP,YAWEAP | 已收录 | — | R+M |
| `BuildRadar` | — | `rulesmd.ini:3076` = GAAIRC,NARADR,AMRADR,NAPSIS | 已收录 | — | R+M |
| `ConcreteWalls` | — | `rulesmd.ini:3077` = GAWALL,NAWALL,GAFWLL | 已收录 | — | R+M |
| `NSGates` | — | `rulesmd.ini:3078` = GADUMY | 已收录 | — | R+M |
| `EWGates` | — | `rulesmd.ini:3079` = GADUMY | 已收录 | — | R+M |
| `BuildNavalYard` | — | `rulesmd.ini:3080` = NAYARD,GAYARD,YAYARD | 已收录 | — | R+M |
| `BuildDummy` | — | `rulesmd.ini:3081` = GAPILL,NALASR,YAGGUN | 默认 `none`；AI | — | R+M |
| `NeutralTechBuildings` | — | `rulesmd.ini:3082` = CAAIRP,CATHOSP,CAOILD,CAOUTP,... | 已收录 | — | R+M |
| `AlliedBaseDefenses` | — | `rulesmd.ini:3084` = GAPILL,ATESLA,NASAM | AI | — | R+M |
| `SovietBaseDefenses` | — | `rulesmd.ini:3085` = NALASR,NABNKR,TESLA,NAFLAK | AI | — | R+M |
| `ThirdBaseDefenses` | — | `rulesmd.ini:3086` = YAGGUN,YAPSYT,NATBNK | AI | — | R+M |
| `AIForcePredictionFudge` | read_ares_int_list, read_int_list | `rulesmd.ini:3087` = 5,25,80 | AI | — | R+E+M |
| `GDIWallDefense` | — | `rulesmd.ini:3095` = 6 | 默认 `6`；AI | — | R+M |
| `GDIWallDefenseCoefficient` | — | `rulesmd.ini:3096` = 3 | 默认 `3`；AI | — | R+M |
| `NodBaseDefenseCoefficient` | — | `rulesmd.ini:3097` = 1.2 | AI | — | R+M |
| `GDIBaseDefenseCoefficient` | — | `rulesmd.ini:3098` = 1.5 | AI | — | R+M |
| `MaximumBaseDefenseValue` | — | `rulesmd.ini:3099` = 60 | AI | — | R+M |
| `ComputerBaseDefenseResponse` | read_int | `rulesmd.ini:3100` = 3 | 默认 `3`；AI | — | R+E+M |
| `AttackInterval` | — | `rulesmd.ini:3102` = 0.5 | 默认 `3`；AI | — | R+M |
| `AttackDelay` | read_double | `rulesmd.ini:3103` = 0.5 | 默认 `5`；AI | — | R+E+M |
| `PatrolScan` | read_double_bits | `rulesmd.ini:3104` = .016 | 已收录 | — | R+E+M |
| `CreditReserve` | read_int | `rulesmd.ini:3105` = 100 | 已收录 | — | R+E+M |
| `PathDelay` | read_double | `rulesmd.ini:3106` = .01 | 已收录 | — | R+E+M |
| `BlockagePathDelay` | read_int | `rulesmd.ini:3107` = 60 | General | — | R+E+M |
| `AutocreateTime` | — | `rulesmd.ini:3108` = 1 | 默认 `5`；AI | — | R+M |
| `InfantryReserve` | — | `rulesmd.ini:3109` = 50000 | 默认 `2000`；AI | — | R+M |
| `InfantryBaseMult` | — | `rulesmd.ini:3110` = 1 | 默认 `2`；AI | — | R+M |
| `PowerSurplus` | read_int | `rulesmd.ini:3111` = 50 | 默认 `50`；AI | — | R+E+M |
| `BaseSizeAdd` | — | `rulesmd.ini:3112` = 3 | 默认 `3`；AI | — | R+M |
| `RefineryRatio` | — | `rulesmd.ini:3113` = .16 | 默认 `.16`；AI | — | R+M |
| `RefineryLimit` | — | `rulesmd.ini:3114` = 4 | 默认 `4`；AI | — | R+M |
| `BarracksRatio` | — | `rulesmd.ini:3115` = .16 | 默认 `.16`；AI | — | R+M |
| `BarracksLimit` | — | `rulesmd.ini:3116` = 2 | 默认 `2`；AI | — | R+M |
| `WarRatio` | — | `rulesmd.ini:3117` = .1 | 默认 `.1`；AI | — | R+M |
| `WarLimit` | — | `rulesmd.ini:3118` = 2 | 默认 `2`；AI | — | R+M |
| `DefenseRatio` | — | `rulesmd.ini:3119` = .4 | 默认 `.5`；AI | — | R+M |
| `DefenseLimit` | — | `rulesmd.ini:3120` = 40 | 默认 `40`；AI | — | R+M |
| `AARatio` | — | `rulesmd.ini:3121` = .14 | 默认 `.14`；AI | — | R+M |
| `AALimit` | — | `rulesmd.ini:3122` = 10 | 默认 `10`；AI | — | R+M |
| `TeslaRatio` | — | `rulesmd.ini:3123` = .16 | 默认 `.16`；AI | — | R+M |
| `TeslaLimit` | — | `rulesmd.ini:3124` = 10 | 默认 `10`；AI | — | R+M |
| `HelipadRatio` | — | `rulesmd.ini:3125` = .1 | 默认 `.12`；AI | — | R+M |
| `HelipadLimit` | — | `rulesmd.ini:3126` = 2 | 默认 `5`；AI | — | R+M |
| `AirstripRatio` | — | `rulesmd.ini:3127` = .12 | 默认 `.12`；AI | — | R+M |
| `AirstripLimit` | — | `rulesmd.ini:3128` = 0 | 默认 `5`；AI | — | R+M |
| `CompEasyBonus` | read_bool | `rulesmd.ini:3129` = no | 已收录 | — | R+E+M |
| `Paranoid` | read_bool | `rulesmd.ini:3130` = yes | 默认 `yes`；General | — | R+E+M |
| `PowerEmergency` | — | `rulesmd.ini:3131` = 75% | AI | — | R+M |
| `AIBaseSpacing` | read_int | `rulesmd.ini:3132` = 1 | AI | — | R+E+M |

## [AudioVisual]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `DetailMinFrameRateNormal` | read_int | `rulesmd.ini:596` = 15 | 默认 `15`；AudioVisual | — | R+E+M |
| `DetailMinFrameRateMovie` | read_int | `rulesmd.ini:597` = 20 | 默认 `20`；AudioVisual | — | R+E+M |
| `DetailBufferZoneWidth` | read_int | `rulesmd.ini:598` = 5 | 默认 `?`；AudioVisual | — | R+E+M |
| `LineTrailColorOverride` | read_color_rgb | `rulesmd.ini:600` = 0,0,0 | AudioVisual | — | R+E+M |
| `ChronoBeamColor` | read_color_rgb | `rulesmd.ini:601` = 128,200,255 | 默认 `128,200,255`；AudioVisual | — | R+E+M |
| `MagnaBeamColor` | — | `rulesmd.ini:602` = 255,200,255 | AudioVisual | — | R+M |
| `OreTwinkleChance` | read_int | `rulesmd.ini:603` = 30 | 默认 `50`；AudioVisual | — | R+E+M |
| `CreateInfantrySound` | — | `rulesmd.ini:604` =  | AudioVisual | — | R+M |
| `CreateUnitSound` | — | `rulesmd.ini:605` =  | — | — | R+? |
| `CreateAircraftSound` | — | `rulesmd.ini:606` =  | AudioVisual | — | R+M |
| `SpySatActivationSound` | — | `rulesmd.ini:608` = SpyUplinkOn | 默认 `none`；AudioVisual | — | R+M |
| `SpySatDeactivationSound` | — | `rulesmd.ini:609` = SpyUplinkOff | 默认 `none`；AudioVisual | — | R+M |
| `UpgradeVeteranSound` | — | `rulesmd.ini:611` = UpgradeVeteran | 默认 `none`；AudioVisual | — | R+M |
| `UpgradeEliteSound` | — | `rulesmd.ini:612` = UpgradeElite | 默认 `none`；AudioVisual | — | R+M |
| `BaseUnderAttackSound` | read_name | `rulesmd.ini:613` = BaseUnderAttackSiren | 默认 `none`；AudioVisual | — | R+E+M |
| `BuildingGarrisonedSound` | read_name | `rulesmd.ini:614` = BuildingGarrisoned | 默认 `none`；AudioVisual | — | R+E+M |
| `BuildingRepairedSound` | — | `rulesmd.ini:615` = BuildingRepaired | 默认 `none`；AudioVisual | — | R+M |
| `CheerSound` | — | `rulesmd.ini:616` = Cheer | 默认 `none`；AudioVisual | — | R+M |
| `PlaceBeaconSound` | — | `rulesmd.ini:617` = BeaconPlaced | 默认 `none`；AudioVisual | — | R+M |
| `DirectRockingCoefficient` | read_float | `rulesmd.ini:620` = 1.5 | 默认 `0.0`；AudioVisual | — | R+E+M |
| `FallBackCoefficient` | read_float | `rulesmd.ini:621` = 0.1 | 默认 `0.0`；AudioVisual | — | R+E+M |
| `LaserTargetColor` | read_int, read_phobos_nullable_int | `rulesmd.ini:625` = 4 | 默认 `0`；AudioVisual | — | R+E+M |
| `IronCurtainColor` | read_int | `rulesmd.ini:626` = 0 | AudioVisual | — | R+E+M |
| `BerserkColor` | read_int | `rulesmd.ini:627` = 4 | 默认 `0`；AudioVisual | — | R+E+M |
| `ForceShieldColor` | read_int | `rulesmd.ini:628` = 6 | 默认 `0`；AudioVisual | — | R+E+M |
| `StartPlanningModeSound` | — | `rulesmd.ini:630` = PlanningModeStart | 默认 `none`；AudioVisual | — | R+M |
| `EndPlanningModeSound` | — | `rulesmd.ini:631` = PlanningModeEnd | 默认 `none`；AudioVisual | — | R+M |
| `AddPlanningModeCommandSound` | — | `rulesmd.ini:632` = PlanningModeAdd | AudioVisual | — | R+M |
| `ExecutePlanSound` | — | `rulesmd.ini:633` =  | 默认 `none`；AudioVisual | — | R+M |
| `CratePromoteSound` | read_name | `rulesmd.ini:635` = CratePromoted | AudioVisual | — | R+E+M |
| `CrateMoneySound` | read_name | `rulesmd.ini:636` = CrateMoney | AudioVisual | — | R+E+M |
| `CrateRevealSound` | read_name | `rulesmd.ini:637` = CrateReveal | AudioVisual | — | R+E+M |
| `CrateFireSound` | read_name | `rulesmd.ini:638` = CrateFirePower | AudioVisual | — | R+E+M |
| `CrateArmourSound` | read_name | `rulesmd.ini:639` = CrateArmor | AudioVisual | — | R+E+M |
| `CrateSpeedSound` | read_name | `rulesmd.ini:640` = CrateSpeed | AudioVisual | — | R+E+M |
| `CrateUnitSound` | read_name | `rulesmd.ini:641` = CrateFreeUnit | AudioVisual | — | R+E+M |
| `GUIMainButtonSound` | read_name | `rulesmd.ini:643` = MenuClick | 已收录 | — | R+E+M |
| `GUIBuildSound` | — | `rulesmd.ini:644` = MenuClick | 已收录 | — | R+M |
| `GUITabSound` | — | `rulesmd.ini:645` = MenuTab | 已收录 | — | R+M |
| `GUIOpenSound` | — | `rulesmd.ini:646` = MenuACBOpen | 已收录 | — | R+M |
| `GUICloseSound` | — | `rulesmd.ini:647` = MenuACBClose | 已收录 | — | R+M |
| `GUIMoveOutSound` | read_name | `rulesmd.ini:648` = MenuSlideOut | 已收录 | — | R+E+M |
| `GUIMoveInSound` | read_name | `rulesmd.ini:649` = MenuSlideIn | 已收录 | — | R+E+M |
| `GUIComboOpenSound` | read_name | `rulesmd.ini:650` = MenuACBOpen | 已收录 | — | R+E+M |
| `GUIComboCloseSound` | read_name | `rulesmd.ini:651` = MenuACBClose | 已收录 | — | R+E+M |
| `GUICheckboxSound` | read_name | `rulesmd.ini:652` = MenuClick | 已收录 | — | R+E+M |
| `ScoreAnimSound` | — | `rulesmd.ini:654` = ScoreEmblemSoundLoop | 已收录 | — | R+M |
| `SinkingSound` | — | `rulesmd.ini:656` = GenLargeWaterDie | 默认 `none`；AudioVisual | — | R+M |
| `ImpactWaterSound` | read_name | `rulesmd.ini:657` = ExplosionWaterLarge | AudioVisual | — | R+E+M |
| `ImpactLandSound` | read_name | `rulesmd.ini:658` =  | AudioVisual/TechnoTypes | — | R+E+M |
| `BombTickingSound` | — | `rulesmd.ini:659` = CrazyIvanBombTick | 默认 `none`；AudioVisual | — | R+M |
| `ChronoInSound` | read_name | `rulesmd.ini:660` = ChronoMinerTeleport | 默认 `ChronoMinerTeleport`；AudioVisual | — | R+E+M |
| `ChronoOutSound` | read_name | `rulesmd.ini:661` = ChronoMinerTeleport | 默认 `ChronoMinerTeleport`；AudioVisual | — | R+E+M |
| `BombAttachSound` | — | `rulesmd.ini:662` = CrazyIvanAttack | 默认 `none`；AudioVisual | — | R+M |
| `YuriMindControlSound` | — | `rulesmd.ini:663` = YuriMindControl | 默认 `none`；AudioVisual | — | R+M |
| `PoseDir` | read_int | `rulesmd.ini:667` = 2 | 默认 `0`；AudioVisual | — | R+E+M |
| `DeployDir` | read_int, read_string_with | `rulesmd.ini:668` = 2 | 默认 `0`；AudioVisual/VehicleTypes | — | R+E+M |
| `WaypointAnimationSpeed` | — | `rulesmd.ini:670` = 10 | 默认 `12`；AudioVisual | — | R+M |
| `DigSound` | read_name | `rulesmd.ini:672` = NukeSiren | 默认 `none`；AudioVisual | — | R+E+M |
| `GateUp` | — | `rulesmd.ini:675` = Dummy | 已收录 | — | R+M |
| `GateDown` | — | `rulesmd.ini:676` = Dummy | 已收录 | — | R+M |
| `ShroudGrow` | read_bool | `rulesmd.ini:677` = no | AudioVisual | — | R+E+M |
| `ScrollMultiplier` | read_double | `rulesmd.ini:678` = .07 | 默认 `1.0`；AudioVisual | — | R+E+M |
| `ShakeScreen` | — | `rulesmd.ini:679` = 400 | AudioVisual | — | R+M |
| `CloakSound` | read_name | `rulesmd.ini:680` = NavalUnitEmerge | AudioVisual/Technos | — | R+E+M |
| `SellSound` | read_name | `rulesmd.ini:681` = SellBuilding | 已收录 | — | R+E+M |
| `GameClosed` | — | `rulesmd.ini:682` = GameClosed | AudioVisual | — | R+M |
| `IncomingMessage` | — | `rulesmd.ini:683` = MessageText | 已收录 | — | R+M |
| `MessageCharTyped` | — | `rulesmd.ini:684` = TextBleep | 默认 `none`；AudioVisual | — | R+M |
| `SystemError` | — | `rulesmd.ini:685` = GenericBeep | 已收录 | — | R+M |
| `OptionsChanged` | — | `rulesmd.ini:686` = OptionsChanged | 已收录 | — | R+M |
| `GameForming` | — | `rulesmd.ini:687` = NewGame | 已收录 | — | R+M |
| `PlayerJoined` | — | `rulesmd.ini:689` = PlayerJoined | 已收录 | — | R+M |
| `Construction` | — | `rulesmd.ini:690` = Dummy | 默认 `none`；AudioVisual | — | R+M |
| `CreditTicks` | read_list | `rulesmd.ini:691` = CreditUp,CreditDown | 默认 `none,none`；AudioVisual | — | R+E+M |
| `BuildingDieSound` | read_name | `rulesmd.ini:692` = BuildingGenericDie | 默认 `none`；AudioVisual | — | R+E+M |
| `BuildingSlam` | — | `rulesmd.ini:693` = PlaceBuilding | 默认 `none`；AudioVisual | — | R+M |
| `RadarOn` | — | `rulesmd.ini:694` = RadarOn | 已收录 | — | R+M |
| `RadarOff` | — | `rulesmd.ini:695` = RadarOff | 已收录 | — | R+M |
| `MovieOn` | — | `rulesmd.ini:696` = MovieOn | 默认 `none`；AudioVisual | — | R+M |
| `MovieOff` | — | `rulesmd.ini:697` = MovieOff | 默认 `none`；AudioVisual | — | R+M |
| `ScoldSound` | — | `rulesmd.ini:698` = MenuScold | 已收录 | — | R+M |
| `TeslaCharge` | — | `rulesmd.ini:699` = TeslaCoilPowerUp | 默认 `none`；AudioVisual | — | R+M |
| `TeslaZap` | — | `rulesmd.ini:700` =  | 默认 `none`；AudioVisual | — | R+M |
| `BuildingDamageSound` | — | `rulesmd.ini:701` = BuildingDamaged | 默认 `none`；AudioVisual | — | R+M |
| `ChuteSound` | read_name | `rulesmd.ini:702` = ParachuteDrop | 默认 `none`；AudioVisual | — | R+E+M |
| `GenericClick` | — | `rulesmd.ini:703` = MenuClick | 默认 `none`；AudioVisual | — | R+M |
| `GenericBeep` | read_name | `rulesmd.ini:704` = GenericBeep | 默认 `none`；AudioVisual | — | R+E+M |
| `BuildingDrop` | — | `rulesmd.ini:705` = PlaceBuilding | 默认 `none`；AudioVisual | — | R+M |
| `StopSound` | read_type_name | `rulesmd.ini:706` = CommandBar | 默认 `no`；AudioVisual | — | R+E+M |
| `GuardSound` | — | `rulesmd.ini:707` = CommandBar | 已收录 | — | R+M |
| `ScatterSound` | — | `rulesmd.ini:708` = CommandBar | 默认 `none`；AudioVisual | — | R+M |
| `DeploySound` | read_name | `rulesmd.ini:709` =  | 默认 `none`；AudioVisual/InfantryTypes/VehicleTypes | — | R+E+M |
| `StormSound` | read_name | `rulesmd.ini:710` = WeatherIntro | 默认 `none`；AudioVisual | — | R+E+M |
| `LightningSounds` | read_list | `rulesmd.ini:711` = WeatherStrike | 默认 `XXXX (Dummy)` | — | R+E+M |
| `ShellButtonSlideSound` | read_name | `rulesmd.ini:712` =  | 默认 `none`；AudioVisual | — | R+E+M |
| `VoiceIFVRepair` | — | `rulesmd.ini:715` = IFVMove | 默认 `none`；AudioVisual | — | R+M |
| `SlavesFreeSound` | read_name | `rulesmd.ini:716` = SlaveWorkerLiberated | 默认 `SlaveWorkerLiberated ...`；AudioVisual | — | R+E+M |
| `SlaveMinerDeploySound` | — | `rulesmd.ini:717` = SlaveMinerDeploy | 默认 `none`；AudioVisual | — | R+M |
| `SlaveMinerUndeploySound` | — | `rulesmd.ini:718` = SlaveMinerDeploy | 默认 `none`；AudioVisual | — | R+M |
| `BunkerWallsUpSound` | read_name | `rulesmd.ini:719` = TankBunkerUp | 默认 `none`；BuildingTypes | — | R+E+M |
| `BunkerWallsDownSound` | read_name | `rulesmd.ini:720` = TankBunkerDown | 默认 `none`；BuildingTypes | — | R+E+M |
| `RepairBridgeSound` | read_name | `rulesmd.ini:721` = BridgeRepaired | 默认 `none`；AudioVisual | — | R+E+M |
| `PsychicDominatorActivateSound` | read_name | `rulesmd.ini:722` = PsychicDominatorActivate | 默认 `none`；AudioVisual | — | R+E+M |
| `GeneticMutatorActivateSound` | read_name | `rulesmd.ini:723` = GeneticMutatorActivate | 默认 `none`；AudioVisual | — | R+E+M |
| `PsychicRevealActivateSound` | — | `rulesmd.ini:724` = PsychicRevealActivate | 默认 `none`；AudioVisual | — | R+M |
| `MasterMindOverloadDeathSound` | — | `rulesmd.ini:725` = MasterMindOverloadVoice | 默认 `none`；AudioVisual | — | R+M |
| `MindClearedSound` | — | `rulesmd.ini:726` = MindCleared | 默认 `none`；TechnoTypes | — | R+M |
| `EnterGrinderSound` | — | `rulesmd.ini:727` = GrinderGrinding | 默认 `none`；AudioVisual/Technos | — | R+M |
| `LeaveGrinderSound` | — | `rulesmd.ini:728` =  | 默认 `none`；AudioVisual | — | R+M |
| `EnterBioReactorSound` | — | `rulesmd.ini:729` = BioReactorEnter | 默认 `none`；AudioVisual/Technos | — | R+M |
| `LeaveBioReactorSound` | — | `rulesmd.ini:730` = BioReactorEnter | 默认 `none`；AudioVisual/Technos | — | R+M |
| `ActivateSound` | — | `rulesmd.ini:731` =  | 默认 `none`；AudioVisual/Technos | — | R+M |
| `DeactivateSound` | — | `rulesmd.ini:732` =  | 默认 `none`；AudioVisual/Technos | — | R+M |
| `AirstrikeAbortSound` | — | `rulesmd.ini:733` = MIGMissionAborted | AudioVisual | — | R+M |
| `AirstrikeAttackVoice` | — | `rulesmd.ini:734` = MIGMove | 默认 `none`；AudioVisual | — | R+M |
| `SpyPlaneCamera` | — | `rulesmd.ini:735` = SpyPlaneSnapshot | 默认 `none`；AudioVisual | — | R+M |
| `SpyPlaneCameraFrames` | read_int | `rulesmd.ini:736` = 16 | 默认 `0`；AudioVisual | — | R+E+M |
| `DiskLaserChargeUp` | — | `rulesmd.ini:737` = FloatingDiscChargeUp | AudioVisual | — | R+M |
| `LetsDoTheTimeWarpOutAgain` | — | `rulesmd.ini:738` = ChronoScreenSound | AudioVisual | — | R+M |
| `LetsDoTheTimeWarpInAgain` | — | `rulesmd.ini:739` = ChronoScreenSoundAgain | AudioVisual | — | R+M |
| `Smoke` | — | `rulesmd.ini:741` = xxxx | 默认 `none`；AudioVisual | — | R+M |
| `EliteFlashTimer` | read_int | `rulesmd.ini:747` = 150 | 默认 `100`；AudioVisual | — | R+E+M |
| `AllyReveal` | read_bool | `rulesmd.ini:751` = yes | 默认 `yes`；AudioVisual | — | R+E+M |
| `ConditionRed` | read_double, read_phobos_nullable_double | `rulesmd.ini:752` = 25% | 默认 `50%`；General/AudioVisual | — | R+E+M |
| `ConditionYellow` | read_double, read_phobos_nullable_double | `rulesmd.ini:753` = 50% | 默认 `50%`；General/AudioVisual | — | R+E+M |
| `DropZoneRadius` | read_range | `rulesmd.ini:754` = 4 | AudioVisual | — | R+E+M |
| `EnemyHealth` | — | `rulesmd.ini:755` = yes | 已收录 | — | R+M |
| `Gravity` | read_int, read_phobos_nullable_double | `rulesmd.ini:756` = 6 | 默认 `3`；AudioVisual | — | R+E+M |
| `IdleActionFrequency` | read_double | `rulesmd.ini:757` = .15 | 默认 `.083`；General/AudioVisual | — | R+E+M |
| `MessageDelay` | read_double_bits | `rulesmd.ini:758` = .6 | 默认 `0.6`；General/AudioVisual | — | R+E+M |
| `MovieTime` | — | `rulesmd.ini:759` = .06 | 已收录 | — | R+M |
| `NamedCivilians` | — | `rulesmd.ini:760` = no | 默认 `no`；General | — | R+M |
| `SavourDelay` | read_double | `rulesmd.ini:761` = .1 | 默认 `0.03`；General/AudioVisual | — | R+E+M |
| `ShroudRate` | read_double_bits | `rulesmd.ini:762` = 4 | 默认 `4`；General/AudioVisual | — | R+E+M |
| `FogRate` | read_double_bits | `rulesmd.ini:763` = .01 | 已收录 | — | R+E+M |
| `IceGrowthRate` | read_double | `rulesmd.ini:764` = 1.5 | 已收录 | — | R+E+M |
| `IceSolidifyFrameTime` | read_int | `rulesmd.ini:765` = 1000 | 已收录 | — | R+E+M |
| `IceCrackSounds` | — | `rulesmd.ini:766` =  | 已收录 | — | R+M |
| `AmbientChangeRate` | read_double_bits | `rulesmd.ini:767` = .2 | AudioVisual | — | R+E+M |
| `AmbientChangeStep` | read_double_bits | `rulesmd.ini:768` = .2 | AudioVisual | — | R+E+M |
| `SpeakDelay` | read_double | `rulesmd.ini:770` = 2 | 已收录 | — | R+E+M |
| `TimerWarning` | — | `rulesmd.ini:771` = 2 | 已收录 | — | R+M |
| `ExtraUnitLight` | — | `rulesmd.ini:772` = .2 | 默认 `0.0`；AudioVisual | — | R+M |
| `ExtraInfantryLight` | — | `rulesmd.ini:773` = .2 | 默认 `0.0`；AudioVisual | — | R+M |
| `ExtraAircraftLight` | — | `rulesmd.ini:774` = .2 | 默认 `0.0`；AudioVisual | — | R+M |
| `LocalRadarColor` | — | `rulesmd.ini:776` = 0,255,0 | 已收录 | — | R+M |

## [CrateRules]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `CrateMaximum` | read_int | `rulesmd.ini:783` = 255 | 默认 `255`；CrateRules | — | R+E+M |
| `CrateMinimum` | read_int | `rulesmd.ini:784` = 1 | 默认 `1`；CrateRules | — | R+E+M |
| `CrateRadius` | read_range | `rulesmd.ini:785` = 3.0 | 默认 `2.5 (640 leptons)`；CrateRules | — | R+E+M |
| `CrateRegen` | read_double | `rulesmd.ini:786` = 3 | 默认 `10.0`；CrateRules | — | R+E+M |
| `SilverCrate` | — | `rulesmd.ini:787` = HealBase | 默认 `HealBase`；CrateRules | — | R+M |
| `SoloCrateMoney` | read_int | `rulesmd.ini:788` = 5000 | 默认 `2000`；CrateRules | — | R+E+M |
| `UnitCrateType` | — | `rulesmd.ini:789` = none | 默认 `none`；CrateRules | — | R+M |
| `WoodCrate` | — | `rulesmd.ini:790` = Money | 默认 `Money`；CrateRules | — | R+M |
| `WaterCrate` | — | `rulesmd.ini:791` = Money | 默认 `Money`；CrateRules | — | R+M |
| `HealCrateSound` | — | `rulesmd.ini:792` = HealCrate | 默认 `none`；CrateRules | — | R+M |
| `WoodCrateImg` | — | `rulesmd.ini:793` = CRATE | 默认 `none`；CrateRules | — | R+M |
| `CrateImg` | — | `rulesmd.ini:794` = CRATE | 默认 `none`；CrateRules | — | R+M |
| `WaterCrateImg` | — | `rulesmd.ini:795` = WCRATE | 默认 `none`；CrateRules | — | R+M |
| `FreeMCV` | read_bool | `rulesmd.ini:796` = yes | 默认 `no in vanilla, but in...`；CrateRules | — | R+E+M |

## [MultiplayerDialogSettings]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `MinMoney` | — | `rulesmd.ini:3018` = 5000 | 默认 `2500`；MultiplayerDialogSettings | — | R+M |
| `Money` | — | `rulesmd.ini:3019` = 10000 | — | — | R+? |
| `MaxMoney` | — | `rulesmd.ini:3020` = 10000 | 默认 `10000`；MultiplayerDefaults/MultiplayerDia... | — | R+M |
| `MoneyIncrement` | — | `rulesmd.ini:3021` = 100 | 默认 `100`；MultiplayerDialogSettings | — | R+M |
| `MinUnitCount` | — | `rulesmd.ini:3022` = 0 | 默认 `1`；MultiplayerDialogSettings | — | R+M |
| `UnitCount` | — | `rulesmd.ini:3023` = 10 | 默认 `10`；MultiplayerDialogSettings | — | R+M |
| `MaxUnitCount` | — | `rulesmd.ini:3024` = 10 | 默认 `20`；MultiplayerDialogSettings | — | R+M |
| `TechLevel` | read_int | `rulesmd.ini:3025` = 10 | 默认 `-1 (255 on TechnoTypes)`；MultiplayerDialo... | — | R+E+M |
| `GameSpeed` | — | `rulesmd.ini:3026` = 1 | 默认 `0`；MultiplayerDialogSettings | — | R+M |
| `AIDifficulty` | — | `rulesmd.ini:3027` = 0 | MultiplayerDialogSettings | — | R+M |
| `AIPlayers` | — | `rulesmd.ini:3028` = 0 | MultiplayerDefaults | — | R+M |
| `BridgeDestruction` | — | `rulesmd.ini:3029` = yes | 默认 `true`；MultiplayerDialogSettings | — | R+M |
| `ShadowGrow` | — | `rulesmd.ini:3030` = no | 默认 `from to ; in and .`；MultiplayerDefaults/M... | — | R+M |
| `Shroud` | — | `rulesmd.ini:3031` = yes | 默认 `yes`；MultiplayerDialogSettings | — | R+M |
| `Bases` | — | `rulesmd.ini:3032` = yes | 默认 `yes`；MultiplayerDefaults/MultiplayerDialo... | — | R+M |
| `TiberiumGrows` | — | `rulesmd.ini:3033` = yes | 默认 `yes`；MultiplayerDefaults/MultiplayerDialo... | — | R+M |
| `Crates` | — | `rulesmd.ini:3034` = yes | 默认 `yes`；MultiplayerDefaults/MultiplayerDialo... | — | R+M |
| `CaptureTheFlag` | — | `rulesmd.ini:3035` = no | 默认 `no`；MultiplayerDefaults/MultiplayerDialog... | — | R+M |
| `HarvesterTruce` | — | `rulesmd.ini:3036` = no | 默认 `no`；MultiplayerDialogSettings | — | R+M |
| `MultiEngineer` | — | `rulesmd.ini:3037` = no | 默认 `no`；MultiplayerDialogSettings | — | R+M |
| `AlliesAllowed` | read_bool | `rulesmd.ini:3038` = no | 默认 `no`；MultiplayerDialogSettings | — | R+E+M |
| `ShortGame` | — | `rulesmd.ini:3039` = yes | 默认 `yes`；Skirmish/LAN/WonlinePref/Multiplayer... | — | R+M |
| `FogOfWar` | — | `rulesmd.ini:3040` = no | 默认 `no`；SpecialFlags/MultiplayerDialogSettings | — | R+M |
| `MCVRedeploys` | — | `rulesmd.ini:3041` = yes | 默认 `yes`；MultiplayerDialogSettings | — | R+M |
| `AllyChangeAllowed` | read_bool | `rulesmd.ini:3042` = yes | 默认 `yes`；MultiplayerDialogSettings | — | R+E+M |

## [MultiplayerDefaults]

零售 `rulesmd.ini` 没有 `[MultiplayerDefaults]` 节；不要凭记忆补。

## [Powerups]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Armor` | read_double, read_name, read_string | `rulesmd.ini:30346` = 10,ARMOR,yes,1.5 | 默认 `1.0`；Difficulty | — | R+E+M |
| `Firepower` | read_double | `rulesmd.ini:30347` = 10,FIREPOWR,yes,2.0 | — | — | R+E+? |
| `HealBase` | — | `rulesmd.ini:30348` = 10,HEALALL,yes | 默认 `1, ,0 from to ; 1, ,n...`；Powerups | — | R+M |
| `Money` | — | `rulesmd.ini:30349` = 20,MONEY,yes,2000 | — | — | R+? |
| `Reveal` | — | `rulesmd.ini:30350` = 10,REVEAL,yes | 默认 `1, ,0 from to ; 1, ,n...`；Powerups | — | R+M |
| `Speed` | read_speed, read_techno_speed | `rulesmd.ini:30351` = 10,SPEED,yes,1.2 | — | — | R+E+? |
| `Veteran` | — | `rulesmd.ini:30352` = 20,VETERAN,yes,1 | 默认 `1, ,0 in ; 1, ,no,0 i...`；Powerups | — | R+M |
| `Unit` | — | `rulesmd.ini:30353` = 20,<none>,no | 默认 `20, ,0 from to ; 20, ...`；Powerups | — | R+M |
| `Invulnerability` | — | `rulesmd.ini:30355` = 0,ARMOR,yes,1.0 | 默认 `3, ,0 from to ; 3, ,n...`；Powerups | — | R+M |
| `IonStorm` | — | `rulesmd.ini:30356` = 0,<none>,yes | — | — | R+? |
| `Gas` | — | `rulesmd.ini:30357` = 0,<none>,yes,100 | 默认 `1, ,0 in ; 1, ,no,0 i...`；Powerups | — | R+M |
| `Tiberium` | read_bool | `rulesmd.ini:30358` = 0,<none>,no | — | — | R+E+? |
| `Pod` | — | `rulesmd.ini:30359` = 0,<none>,no | 默认 `1, ,0 in ; 1, ,no,0 i...`；Powerups | — | R+M |
| `Cloak` | — | `rulesmd.ini:30360` = 0,CLOAK,yes | 默认 `3, ,0 from to ; 3, ,n...`；Powerups | — | R+M |
| `Darkness` | — | `rulesmd.ini:30361` = 0,SHROUDX,yes | 默认 `1, ,0 from to ; 1, ,n...`；Powerups | — | R+M |
| `Explosion` | — | `rulesmd.ini:30362` = 0,<none>,yes,500 | — | — | R+? |
| `ICBM` | — | `rulesmd.ini:30363` = 0,CHEMISLE,yes | 默认 `1, ,0 from to ; 1, ,n...`；Powerups | — | R+M |
| `Napalm` | — | `rulesmd.ini:30364` = 0,<none>,no,600 | 默认 `5, ,0 from to ; 5, ,n...`；Powerups | — | R+M |
| `Squad` | — | `rulesmd.ini:30365` = 0,<none>,no | 默认 `20, ,0 from to ; 20, ...`；Powerups | — | R+M |

## [SpecialWeapons]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `NukeWarhead` | — | `rulesmd.ini:584` = Nuke | 默认 `0`；SpecialWeapons | — | R+M |
| `NukeDown` | — | `rulesmd.ini:585` = NukeDown | 默认 `0`；SpecialWeapons | — | R+M |
| `NukeProjectile` | — | `rulesmd.ini:586` = NukeUp | 默认 `0`；SpecialWeapons | — | R+M |
| `EMPulseWarhead` | — | `rulesmd.ini:587` = EMPuls | 已收录 | — | R+M |
| `EMPulseProjectile` | — | `rulesmd.ini:588` = PulsPr | 已收录 | — | R+M |
| `MutateWarhead` | — | `rulesmd.ini:589` = Mutate | 默认 `none`；SpecialWeapons | — | R+M |
| `MutateExplosionWarhead` | — | `rulesmd.ini:590` = MutateExplosion | SpecialWeapons | — | R+M |

## [Maximums]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Players` | — | `rulesmd.ini:3056` = 8 | 已收录 | — | R+M |

## [Colors]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `LightGold` | — | `rulesmd.ini:3368` = 25,255,255 | — | — | R+? |
| `Gold` | — | `rulesmd.ini:3369` = 43,239,255 | — | — | R+? |
| `LightGrey` | — | `rulesmd.ini:3370` = 0,0,240 | — | — | R+? |
| `Grey` | — | `rulesmd.ini:3371` = 0,0,131 | — | — | R+? |
| `Red` | — | `rulesmd.ini:3372` = 20,255,184 | 默认 `1.0`；Lighting | — | R+M |
| `DarkRed` | — | `rulesmd.ini:3373` = 0,230,255 | — | — | R+? |
| `Orange` | — | `rulesmd.ini:3374` = 25,230,255 | — | — | R+? |
| `Magenta` | — | `rulesmd.ini:3375` = 221,102,255 | — | — | R+? |
| `Purple` | — | `rulesmd.ini:3376` = 201,201,189 | — | — | R+? |
| `LightBlue` | — | `rulesmd.ini:3377` = 119,143,255 | — | — | R+? |
| `DarkBlue` | — | `rulesmd.ini:3378` = 153,214,212 | — | — | R+? |
| `NeonBlue` | — | `rulesmd.ini:3379` = 185,156,238 | — | — | R+? |
| `DarkSky` | — | `rulesmd.ini:3380` = 131,200,230 | — | — | R+? |
| `Green` | — | `rulesmd.ini:3381` = 104,241,195 | 默认 `1.0`；Lighting | — | R+M |
| `DarkGreen` | — | `rulesmd.ini:3382` = 81,200,210 | — | — | R+? |
| `NeonGreen` | — | `rulesmd.ini:3383` = 0,0,0 | — | — | R+? |
| `Yellow` | — | `rulesmd.ini:3384` = 38,159,255 | — | — | R+? |
| `Purple2` | — | `rulesmd.ini:3385` = 211,201,189 | — | — | R+? |
| `Purple3` | — | `rulesmd.ini:3386` = 191,201,189 | — | — | R+? |
| `AlliedLoad` | — | `rulesmd.ini:3393` = 164,255,255 | — | — | R+? |
| `SovietLoad` | — | `rulesmd.ini:3394` = 0,235,255 | — | — | R+? |

## [Countries]

`[Countries]` 在零售 `rulesmd.ini` 中只有 `registry_index` 数字键，按规则不进入字段表；用 `field-catalog.json` 过滤 `kind=registry_index` 查询。

## [Sides]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `GDI` | — | `rulesmd.ini:985` = British,French,Germans,Americ... | — | — | R+? |
| `Nod` | — | `rulesmd.ini:986` = Russians,Africans,Confederati... | — | — | R+? |
| `ThirdSide` | — | `rulesmd.ini:987` = YuriCountry | — | — | R+? |
| `Civilian` | read_bool | `rulesmd.ini:989` = Neutral | 默认 `no`；InfantryTypes | — | R+E+M |
| `Mutant` | — | `rulesmd.ini:990` = Special | — | — | R+? |

## [Houses]

零售 `rulesmd.ini` 没有 `[Houses]` 节；不要凭记忆补。

## [IQ]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `MaxIQLevels` | read_int | `rulesmd.ini:3158` = 5 | 已收录 | — | R+E+M |
| `SuperWeapons` | read_int | `rulesmd.ini:3159` = 4 | 默认 `0`；IQ | — | R+E+M |
| `Production` | read_int | `rulesmd.ini:3160` = 5 | 默认 `5`；IQ | — | R+E+M |
| `GuardArea` | read_int | `rulesmd.ini:3161` = 2 | Houses | — | R+E+M |
| `RepairSell` | read_int | `rulesmd.ini:3162` = 1 | 已收录 | — | R+E+M |
| `AutoCrush` | read_int | `rulesmd.ini:3163` = 2 | Houses | — | R+E+M |
| `Scatter` | read_bool, read_int | `rulesmd.ini:3164` = 2 | 已收录 | — | R+E+M |
| `ContentScan` | — | `rulesmd.ini:3165` = 3 | Difficulty/IQ | — | R+M |
| `Aircraft` | — | `rulesmd.ini:3166` = 3 | — | — | R+? |
| `Harvester` | read_bool, read_int | `rulesmd.ini:3167` = 2 | 已收录 | — | R+E+M |
| `SellBack` | read_int | `rulesmd.ini:3168` = 2 | 已收录 | — | R+E+M |

## [ElevationModel]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `ElevationIncrement` | read_int | `rulesmd.ini:938` = 4 | 默认 `0`；ElevationModel | — | R+E+M |
| `ElevationIncrementBonus` | read_double_bits | `rulesmd.ini:939` = 2 | 默认 `1.0`；ElevationModel | — | R+E+M |
| `ElevationBonusCap` | read_double_bits | `rulesmd.ini:943` = 2 | 默认 `0.0`；ElevationModel | — | R+E+M |

## [JumpjetControls]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `TurnRate` | — | `rulesmd.ini:572` = 4 | 默认 `3`；JumpjetControls | — | R+M |
| `Speed` | read_speed, read_techno_speed | `rulesmd.ini:573` = 14 | — | — | R+E+? |
| `Climb` | — | `rulesmd.ini:574` = 5 | 默认 `5.0`；JumpjetControls | — | R+M |
| `CruiseHeight` | read_int | `rulesmd.ini:575` = 500 | 默认 `400`；JumpjetControls | — | R+E+M |
| `Acceleration` | read_int | `rulesmd.ini:576` = 2 | 默认 `0.25`；JumpjetControls | — | R+E+M |
| `WobblesPerSecond` | — | `rulesmd.ini:577` = .15 | 默认 `0.25`；JumpjetControls | — | R+M |
| `WobbleDeviation` | — | `rulesmd.ini:578` = 40 | 默认 `40`；JumpjetControls | — | R+M |

## [WallModel]

| Key | 类型/读取器 | 官方零售样本 | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AlliedWallTransparency` | read_bool | `rulesmd.ini:947` = no | 默认 `no`；WallModel | — | R+E+M |
| `WallPenetratorThreshold` | — | `rulesmd.ini:948` = 50% | 默认 `0.5`；WallModel | — | R+M |

## 说明

- 本表按 `rulesmd.ini` 的节内行序排列，只收 `kind=field` 的键；数字键（注册表索引）不混入。
- 零售样本只证明“该值在零售出现”，不证明引擎读取；`E` 来自 `supported-keys-raw.json` 的 `.read_*` 字面量扫描，表驱动读取可能不在其中。
- `[MultiplayerDefaults]`/`[Houses]` 等未出现的节：零售快照中没有，不要凭记忆补；`[Countries]` 只有数字键。
- 加载顺序与覆盖规则见 `references/01-syntax-and-load-order.md`；完整来源规则见 `data/reports/provenance-legend.md`。
