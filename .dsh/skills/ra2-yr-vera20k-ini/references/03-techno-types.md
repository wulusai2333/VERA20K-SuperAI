# 03 · 单位/建筑（TechnoType）字段

由 `data/reports/field-catalog.json` + `data/index/rulesmd.ini.json` 整理（T11）；本页是人读参考，不是生成物，不参与 `verify_data.py` 门禁。每行样本都能在 `data/retail/` 回读。

标记（`+` 连接）：`R` 官方零售 · `E` 引擎实现（VERA20K `.read_*` 扫描） · `M` ModEnc 社区解释 · `R+?` 零售有、无解释 · `R+E+?` 有 R+E 但无 M。`†` 表示 catalog 把同名键跨语境合并（见文末「注意」）；`—` 表示无。

读法：

- `类型/读取器` 只列 VERA20K `.read_*` 读取器名；`—` 不代表引擎不读（表驱动读取不在扫描内，如 `Primary`/`Secondary`）。
- `官方零售样本` 取 catalog `retail.samples` 中的一条：优先该对象节，否则取首个 `rulesmd.ini` 样本；格式 `file:line` = 值（`[节]`）。样本只证明该值在零售出现，不是默认值。
- `ModEnc 默认/解释` 来自 `data/modenc/flags.json`；`默认` 是社区记录，不是零售值。
- `扩展` 只对 `official_retail=false` 的键显示 `ares`/`phobos`/`engine_unclassified`；零售键一律 `—`。
- 抽查：按 Key 回 `field-catalog.json` 的 `entries[]`（`key_lower` 匹配），核对 `kind=field`、`status`（零售表 = `retail_*`，扩展表 = `engine_only`）、`markers`、样本 `file:line`。

## 注册表（registry）

四个对象注册表都在 `rulesmd.ini`；数字键是 `kind=registry_index`，**不进入字段表**。下表从 `data/index/rulesmd.ini.json` 统计（条目数 = 键行数，不是最大编号）：

| 注册表 | 节行 | 条目数 | 编号范围 | 空号 | 首个 / 末个 |
| --- | ---: | ---: | --- | --- | --- |
| `[InfantryTypes]` | `rulesmd.ini:998` | 65 | 1–65 | — | `1=E1` / `65=YADOG` |
| `[VehicleTypes]` | `rulesmd.ini:1069` | 80 | 1–84 | 29, 31, 71, 72 | `1=AMCV` / `84=CIVP` |
| `[AircraftTypes]` | `rulesmd.ini:1159` | 12 | 1–12 | — | `1=APACHE` / `12=CMISL` |
| `[BuildingTypes]` | `rulesmd.ini:1177` | 403 | 1–406 | 253, 273, 304 | `1=GAPOWR` / `406=CALUNR02` |

零售快照观察：四表编号从 **1** 起，`[VehicleTypes]`/`[BuildingTypes]` 有空号；这与阶段一「注册表从 0 起连续（待验证）」不一致。新增条目仍按现有最大编号 +1 追加、不复用空号；引擎是否在首个断号处停止读取，本页不下结论（未验证）。

## 公共 ObjectType / TechnoType 字段

只收 `kind=field` 且 `official_retail=true` 的键；每行标记与样本都可回读 catalog。

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Strength` | read_int | `rulesmd.ini:3726` = 125（`[E1]`） | 已收录；Objects | — | R+E+M |
| `Cost` | read_double, read_int | `rulesmd.ini:3734` = 200（`[E1]`） | 默认 `0`；Techno | — | R+E+M |
| `Speed` | read_speed, read_techno_speed | `rulesmd.ini:3732` = 4（`[E1]`） | — | — | R+E+? |
| `Sight` | read_int | `rulesmd.ini:3731` = 5（`[E1]`） | 默认 `1`；Techno | — | R+E+M |
| `Owner` | read_list | `rulesmd.ini:3733` = British,French,Germans,Americans,Al...（`[E1]`） | 已收录；Techno | — | R+E+M |
| `RequiredHouses` | read_list | `rulesmd.ini:4293` = British（`[SNIPE]`） | 默认 `none`；Techno | — | R+E+M |
| `ForbiddenHouses` | read_list | `rulesmd.ini:3789` = Russians,Confederation,Africans,Ara...（`[ADOG]`） | 已收录 | — | R+E+M |
| `Prerequisite` | read_list | `MPMWMD.ini:80` = NAHAND,NACNST（`[NAWEAP]`） | 已收录；Techno | — | R+E+M |
| `TechLevel` | read_int | `MPMWMD.ini:47` = 11（`[HARV]`） | 默认 `-1`（Techno 255）；多类型 | — | R+E+M |
| `BuildTime` | read_double | `rulesmd.ini:3448` = .8（`[Easy]`） | 默认 `1.0`；Countries/Difficulty†（难度乘数） | — | R+E+M |
| `Power` | read_int | `rulesmd.ini:11636` = 0（`[GACNST]`） | 默认 `0`；Building | — | R+E+M |
| `Armor` | read_double, read_name, read_string | `rulesmd.ini:3729` = none（`[E1]`） | 默认 `1.0`；Difficulty†（难度乘数） | — | R+E+M |
| `Primary` | — | `rulesmd.ini:3718` = M60（`[E1]`） | 默认 `none`；Techno | — | R+M |
| `Secondary` | — | `rulesmd.ini:3719` = Para（`[E1]`） | 默认 `none`；Techno | — | R+M |
| `ElitePrimary` | — | `rulesmd.ini:3761` = M60E（`[E1]`） | 默认 `none`；Techno | — | R+M |
| `EliteSecondary` | — | `rulesmd.ini:3762` = ParaE（`[E1]`） | 默认 `none`；Techno | — | R+M |
| `Points` | read_int | `rulesmd.ini:3736` = 10（`[E1]`） | 默认 `0`；Techno | — | R+E+M |
| `ThreatPosed` | read_int | `rulesmd.ini:3747` = 10（`[E1]`） | 默认 `0`（Building）；Techno | — | R+E+M |
| `Soylent` | read_int | `rulesmd.ini:3735` = 100（`[E1]`） | 已收录；Techno | — | R+E+M |
| `Passengers` | read_int | `rulesmd.ini:6677` = 1（`[FV]`） | 默认 `0`；Vehicle/Aircraft/Building | — | R+E+M |
| `Size` | read_double | `rulesmd.ini:3757` = 1（`[E1]`） | 默认 `1`；Infantry/Vehicle/Aircraft | — | R+E+M |
| `BuildLimit` | read_int | `rulesmd.ini:4119` = 1（`[TANY]`） | 默认 `2147483647`；Techno | — | R+E+M |
| `Ammo` | read_ares_int, read_int | `rulesmd.ini:10615` = 1（`[ORCA]`） | 默认 `-1`；Techno/Weapon | — | R+E+M |
| `GuardRange` | — | `rulesmd.ini:3855` = 9（`[ENGINEER]`） | 已收录；Techno | — | R+M |
| `ROT` | read_int | `rulesmd.ini:5526` = 40（`[DNOA]`） | 默认 `0`；Projectile/Techno | — | R+E+M |
| `Turret` | read_bool | `rulesmd.ini:5515` = no（`[DNOA]`） | 已收录；Vehicle/Building | — | R+E+M |
| `TurretCount` | read_int | `rulesmd.ini:6685` = 4（`[FV]`） | 默认 `0`；Infantry/Vehicle/Aircraft/Building | — | R+E+M |
| `WeaponCount` | read_int | `rulesmd.ini:6686` = 17（`[FV]`） | 已收录；Infantry/Vehicle/Building | — | R+E+M |
| `Storage` | read_int | `rulesmd.ini:5052` = 4（`[SLAV]`） | 默认 `0`；Infantry/Vehicle/Building | — | R+E+M |
| `Dock` | — | `rulesmd.ini:7313` = NAREFN,GAREFN（`[CMON]`） | 已收录；Vehicle/Aircraft | — | R+M |
| `DeploysInto` | — | `rulesmd.ini:6977` = GACNST（`[AMCV]`） | 默认 `none`；Techno | — | R+M |
| `UndeploysInto` | — | `rulesmd.ini:11631` = AMCV（`[GACNST]`） | 默认 `None`；Techno | — | R+M |
| `Cloakable` | read_bool | `rulesmd.ini:7174` = yes（`[DLPH]`） | 默认 `no`；Infantry/Vehicle/Building | — | R+E+M |
| `SelfHealing` | read_bool, read_double | `rulesmd.ini:4120` = yes（`[TANY]`） | 默认 `no`；Techno | — | R+E+M |
| `Trainable` | read_bool | `rulesmd.ini:3813` = no（`[ADOG]`） | 已收录；Techno | — | R+E+M |
| `VeteranAbilities` | read_list | `rulesmd.ini:3755` = STRONGER,FIREPOWER,ROF,SIGHT,FASTER（`[E1]`） | 默认 `None`；Techno | — | R+E+M |
| `EliteAbilities` | read_list | `rulesmd.ini:3756` = SELF_HEAL,STRONGER,FIREPOWER,ROF（`[E1]`） | 默认 `none`；Techno | — | R+E+M |
| `MaxDebris` | read_int | `rulesmd.ini:6634` = 2（`[MTNK]`） | 默认 `0`；Warhead/四类 | — | R+E+M |
| `MinDebris` | read_int | `rulesmd.ini:11643` = 7（`[GACNST]`） | 默认 `0`；Warhead/四类 | — | R+E+M |
| `LegalTarget` | read_bool | `rulesmd.ini:16341` = yes（`[CABHUT]`） | 默认 `yes`；Infantry/Vehicle/Aircraft/Building | — | R+E+M |
| `Nominal` | read_bool | `rulesmd.ini:5334` = yes（`[COW]`） | 默认 `no`；Infantry/Vehicle/Aircraft/Building | — | R+E+M |
| `CanBeHidden` | read_bool | `artmd.ini:731` = no（`[V3ROCKET]`） | 默认 `yes`；Aircraft/Building/Infantry/Vehicle | — | R+E+M |
| `Cameo` | read_name | `artmd.ini:123` = LUNRICON（`[LUNR]`） | 默认 `XXICON`；四类 | — | R+E+M |
| `Crewed` | read_bool | `rulesmd.ini:5528` = no（`[DNOA]`） | 默认 `no`；Vehicle/Aircraft/Building | — | R+E+M |
| `PrimaryFireFLH` | — | `artmd.ini:129` = 75,-50,85（`[LUNR]`） | 默认 `0,0,0`；Infantry/Vehicle/Aircraft/Building | — | R+M |
| `SecondaryFireFLH` | — | `artmd.ini:174` = 90,0,175（`[FLAKT]`） | 默认 `0,0,0`；Infantry/Vehicle/Aircraft/Building | — | R+M |
| `SpeedType` | read_name, read_speed_type | `rulesmd.ini:3965` = Hover（`[JUMPJET]`） | 已收录；四类 | — | R+E+M |
| `MovementZone` | read_name | `rulesmd.ini:3746` = Infantry（`[E1]`） | 默认 `Normal`；Techno | — | R+E+M |
| `Locomotor` | read_name | `rulesmd.ini:3744` = {4A582744-9839-11d1-B709-00A024DDAFD1}（`[E1]`） | 默认 `teleport`；Techno/Warhead | — | R+E+M |
| `Image` | read_int, read_name, read_string | `artmd.ini:122` = LUNR（`[LUNR]`） | — | — | R+E+? |

### R+? 示例（零售有、无 M/E）

下面三行是零售对象节里没有 ModEnc 解释、也没有 `.read_*` 命中的键；保留 `R+?`，不补默认值。

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AddOccupy1` | — | `artmd.ini:1188` = -3,-2（`[YATECH]`） | — | — | R+? |
| `AddOccupy2` | — | `artmd.ini:1189` = -3,-3（`[YATECH]`） | — | — | R+? |
| `AlternateFLH0` | — | `artmd.ini:642` = 0,25,90（`[MIND]`） | — | — | R+? |

## 扩展（engine_only，非原版）

以下键 `official_retail=false`，只有 VERA20K/Ares/Phobos 实现；**不得写成原版**。样本列没有零售行；`类型/读取器` 给出引擎调用点 `file:line`。

### Ares · TechnoType

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AirRate` | read_ares_int @ src/rules/ares_techno_type.rs:1032 | —（零售无） | — | ares | E |
| `AutoRepel` | read_ares_bool @ src/rules/ares_techno_type.rs:681 | —（零售无） | — | ares | E |
| `CanBeReversed` | read_ares_bool @ src/rules/ares_techno_type.rs:985 | —（零售无） | — | ares | E |
| `Carryall.Allowed` | read_ares_nullable_bool @ src/rules/ares_techno_type.rs:995 | —（零售无） | — | ares | E |
| `CivilianEnemy` | read_ares_bool @ src/rules/ares_techno_type.rs:1065 | —（零售无） | — | ares | E |
| `Drain.Amount` | read_ares_int @ src/rules/ares_techno_type.rs:1037 | —（零售无） | — | ares | E |
| `Gattling.Cycle` | read_ares_bool @ src/rules/ares_techno_type.rs:998 | —（零售无） | — | ares | E |
| `NoAmmoWeapon` | read_ares_int @ src/rules/ares_techno_type.rs:1091 | —（零售无） | — | ares | E |
| `PassengerTurret` | read_ares_bool @ src/rules/ares_techno_type.rs:991 | —（零售无） | — | ares | E |
| `RadialIndicatorRadius` | read_ares_nullable_int @ src/rules/ares_techno_type.rs:1175 | —（零售无） | — | ares | E |
| `ReloadAmount` | read_ares_int @ src/rules/ares_techno_type.rs:1087 | —（零售无） | — | ares | E |
| `SelfHealing.Rate` | read_ares_nullable_double_bits @ src/rules/ares_techno_type.rs:1100 | —（零售无） | — | ares | E |
| `TurretROT` | read_ares_nullable_int @ src/rules/native_processing/pass_techno.rs:353 | —（零售无） | — | ares | E |

### 引擎未分类 · TechnoType

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Prerequisite.Lists` | read_int @ src/rules/ares_techno_type.rs:127 | —（零售无） | — | engine_unclassified | E |
| `Prerequisite.RequiredTheaters` | read_list @ src/rules/ares_techno_type.rs:143 | —（零售无） | — | engine_unclassified | E |
| `Prerequisite.StolenTechs` | read_list @ src/rules/ares_techno_type.rs:157 | —（零售无） | — | engine_unclassified | E |
| `EnemyUIName` | read_string_with @ src/rules/ares_techno_type.rs:1124 | —（零售无） | — | engine_unclassified | E |

### Ares · BuildingType

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AIBuildCounts` | read_ares_int_list @ src/rules/ares_building_type.rs:390 | —（零售无） | — | ares | E |
| `AIExtraCounts` | read_ares_int_list @ src/rules/ares_building_type.rs:393 | —（零售无） | — | ares | E |
| `Bunker.Raidable` | read_ares_bool @ src/rules/ares_building_type.rs:333 | —（零售无） | — | ares | E |
| `Degrade.Enabled` | read_ares_bool @ src/rules/ares_building_type.rs:702 | —（零售无） | — | ares | E |
| `EngineerAlwaysCaptureTech` | read_ares_bool @ src/rules/ares_building_type.rs:769 | —（零售无） | — | ares | E |
| `IsPassable` | read_ares_bool @ src/rules/ares_building_type.rs:388 | —（零售无） | — | ares | E |
| `SellTime` | read_ares_nullable_double_bits @ src/rules/ares_building_type.rs:398 | —（零售无） | — | ares | E |
| `TogglePowerAllowed` | read_ares_bool @ src/rules/ares_building_type.rs:775 | —（零售无） | — | ares | E |
| `UnitSell` | read_ares_nullable_bool @ src/rules/ares_building_type.rs:406 | —（零售无） | — | ares | E |

### Phobos · ObjectType

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AirstrikeLineColor` | read_phobos_nullable_color @ src/rules/object_type/reader.rs:331 | —（零售无） | — | phobos | E |
| `FlyNoWobbles` | read_phobos_nullable_bool @ src/rules/object_type/reader.rs:324 | —（零售无） | — | phobos | E |
| `InfantryAutoDeploy` | read_phobos_nullable_bool @ src/rules/object_type/reader.rs:989 | —（零售无） | — | phobos | E |
| `MindControlRangeLimit` | read_phobos_leptons @ src/rules/object_type/reader.rs:875 | —（零售无） | — | phobos | E |
| `PlacementPreview.ShapeFrame` | read_phobos_nullable_int @ src/rules/object_type/reader.rs:260 | —（零售无） | — | phobos | E |
| `ProneSpeed` | read_phobos_nullable_double @ src/rules/object_type/reader.rs:316 | —（零售无） | — | phobos | E |
| `VeteranCritChance` | read_phobos_nullable_double @ src/rules/object_type/reader.rs:643 | —（零售无） | — | phobos | E |

### 引擎未分类 · ObjectType

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AIBuildLimit` | read_int @ src/rules/object_type/reader.rs:408 | —（零售无） | — | engine_unclassified | E |
| `AllowAirstrike` | read_bool_value @ src/rules/object_type/reader.rs:1080 | —（零售无） | — | engine_unclassified | E |
| `AttachEffect.AttachTypes` | read_list @ src/rules/object_type/reader.rs:215 | —（零售无） | — | engine_unclassified | E |
| `DoubleOwned` | read_bool @ src/rules/object_type/reader.rs:389 | —（零售无） | — | engine_unclassified | E |
| `InitialAmmo` | read_int @ src/rules/object_type/reader.rs:694 | —（零售无） | — | engine_unclassified | E |
| `MobileFire` | read_bool @ src/rules/object_type/reader.rs:1044 | —（零售无） | — | engine_unclassified | E |
| `ShieldType` | read_name @ src/rules/object_type/reader.rs:196 | —（零售无） | — | engine_unclassified | E |
| `SuperWeapon2` | read_name @ src/rules/object_type/reader.rs:652 | —（零售无） | — | engine_unclassified | E |
| `Warpable` | read_bool @ src/rules/object_type/reader.rs:867 | —（零售无） | — | engine_unclassified | E |

## 注意

- `†` 合并键：`Armor`/`BuildTime` 的 ModEnc 页是难度/国家乘数语境，TechnoType 的 `Armor=` 是枚举（`none/flak/plate/light/medium/heavy/wood/steel/concrete/special_1/special_2`，见 `references/04-weapons-warheads.md` 的 Verses 位序表）；不要把 M 的 `1.0` 当装甲值或建造时间。
- `Primary`/`Secondary`/`ElitePrimary`/`EliteSecondary` 在 catalog 里是 `retail_only`：引擎经表驱动读取（如 `src/rules/native_processing/pass_techno.rs`），不在 `.read_*` 扫描内；`E` 缺失不等于引擎不读。
- `Ammo` 同时是 Weapon 字段；`ROT` 同时是 Projectile 字段；`MaxDebris`/`MinDebris` 同时是 Warhead 字段。本页按对象字段收录，武器/弹头侧见 04。
- 样本只取 catalog 的 `retail.samples`（最多 5 条）；同一键在别的节另有出现，完整节列表见 catalog 的 `retail.sections`。
- `registry_index` 共 1070 条（catalog 全量），本页 0 行混入；数字键查询用 `field-catalog.json` 过滤 `kind=registry_index`。
- 完整来源规则见 `data/reports/provenance-legend.md`；加载/覆盖规则见 01。
- ModEnc 正文 Public Domain，引用/派生必须署名：ModEnc (https://modenc.renegadeprojects.com), content Public Domain。
