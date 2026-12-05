# 04 · 武器 / 弹头 / 抛射体

由 `data/reports/field-catalog.json` + `data/index/rulesmd.ini.json` 整理（T11）；本页是人读参考，不是生成物，不参与 `verify_data.py` 门禁。每行样本都能在 `data/retail/` 回读。

标记（`+` 连接）：`R` 官方零售 · `E` 引擎实现（VERA20K `.read_*` 扫描） · `M` ModEnc 社区解释 · `R+?` 零售有、无解释 · `R+E+?` 有 R+E 但无 M。`†` 表示 catalog 把同名键跨语境合并（见文末「注意」）；`—` 表示无。

读法：

- `类型/读取器` 只列 VERA20K `.read_*` 读取器名；`—` 不代表引擎不读（表驱动读取不在扫描内）。
- `官方零售样本` 取 catalog `retail.samples` 中的一条：优先该武器/弹头/抛射体节，否则取首个 `rulesmd.ini` 样本；格式 `file:line` = 值（`[节]`）。样本只证明该值在零售出现，不是默认值。
- `ModEnc 默认/解释` 来自 `data/modenc/flags.json`；`默认` 是社区记录，不是零售值。
- `扩展` 只对 `official_retail=false` 的键显示 `ares`/`phobos`/`engine_unclassified`；零售键一律 `—`。
- 抽查：按 Key 回 `field-catalog.json` 的 `entries[]`（`key_lower` 匹配），核对 `kind=field`、`status`（零售表 = `retail_*`，扩展表 = `engine_only`）、`markers`、样本 `file:line`。

## 武器四件套（Primary → Weapon → Projectile/Warhead → Verses）

任一环缺失即无伤害或回退默认；改武器必须四环同查。零售最小完整链如下：

| 环节 | 零售样本（节行 / 键行） | 说明 |
| --- | --- | --- |
| `[E1]` | `rulesmd.ini:3713`：`Primary=M60`（3718）；`Secondary=Para`（3719） | TechnoType 的武器挂点；`Primary`/`Secondary` 指向武器节名。 |
| `[M60]` | `rulesmd.ini:22922`：`Damage=15`（22923）；`ROF=20`（22924）；`Range=4`（22925）；`Projectile=InvisibleLow`（22926）；`Speed=100`（22927）；`Warhead=SA`（22928）；`Report=GIAttack`（22929） | 武器节：伤害、射速、射程、抛射体、弹速、弹头、音效。 |
| `[InvisibleLow]` | `rulesmd.ini:25385`：`Inviso=yes`（25386）；`Image=none`（25387）；`SubjectToCliffs=yes`（25388）；`SubjectToElevation=yes`（25389）；`SubjectToWalls=yes`（25390） | 抛射体节：是否可见、贴地/爬崖/越墙判定。 |
| `[SA]` | `rulesmd.ini:26466`：`Verses=100%,80%,80%,50%,25%,25%,75%,50%,25%,100%,100%`（26469）；`InfDeath=1`（26470）；`AnimList=PIFFPIFF,PIFFPIFF`（26471）；`Bullets=yes`（26472）；`ProneDamage=70%`（26473） | 弹头节：`Verses` 11 项按位对齐；另有死亡动画/音效。 |

注册表：`[Warheads]` 在 `rulesmd.ini:2876`，105 个数字键（1–105，`kind=registry_index`，不进入字段表）；零售没有 `[WeaponTypes]`/`[Projectiles]`，武器/抛射体按名字引用，不靠数字注册表。

## Weapon 字段

只收 `kind=field` 且 `official_retail=true` 的键。

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Damage` | read_ares_nullable_int, read_double_bits, read_int | `artmd.ini:14991` = 20（`[DBRIS1LG]`） | 默认 `0`；Weapon/Particles/VoxelAnims/Animations | — | R+E+M |
| `ROF` | read_double, read_int | `rulesmd.ini:22376` = 10（`[TerrorBomb]`） | 已收录；Countries/Difficulty/Weapon | — | R+E+M |
| `Range` | read_float, read_int, read_range | `rulesmd.ini:22375` = 1.5（`[TerrorBomb]`） | — | — | R+E+? |
| `Projectile` | read_string | `rulesmd.ini:22371` = Invisible（`[TerrorBomb]`） | 已收录；Weapon | — | R+E+M |
| `Warhead` | read_string | `artmd.ini:14993` = HE（`[DBRIS1LG]`） | 已收录；Weapon/VoxelAnims/Particles | — | R+E+M |
| `Speed` | read_speed, read_techno_speed | `rulesmd.ini:573` = 14（`[JumpjetControls]`） | — | — | R+E+? |
| `Burst` | read_int | `rulesmd.ini:22403` = 2（`[JumpCannon]`） | 默认 `1`；Weapon | — | R+E+M |
| `Ammo` | read_ares_int, read_int | `rulesmd.ini:10615` = 1（`[ORCA]`） | 默认 `-1`；Techno/Weapon | — | R+E+M |
| `Report` | — | `artmd.ini:4392` = FIRSTRM1（`[FSIDLE]`） | 默认 `none`；Weapon/Animations | — | R+M |
| `Anim` | — | `rulesmd.ini:22374` = RING1（`[TerrorBomb]`） | 默认 `none`；Weapon | — | R+M |
| `MinimumRange` | read_range | `rulesmd.ini:22509` = 2（`[RPGTower]`） | 默认 `0.0 (no minimum range)`；Weapon | — | R+E+M |
| `CellRangefinding` | read_bool | `rulesmd.ini:22417` = yes（`[BlimpBomb]`） | 默认 `no`；weapons | — | R+E+M |
| `OmniFire` | read_bool | `rulesmd.ini:22422` = yes（`[BlimpBomb]`） | 默认 `no`；Weapon | — | R+E+M |
| `FireOnce` | read_bool | `rulesmd.ini:23786` = no（`[RadEruptionWeapon]`） | 默认 `no`；Weapon | — | R+E+M |
| `Bright` | read_bool | `rulesmd.ini:22487` = true（`[VulcanTower]`） | 默认 `no`；Weapon/Warhead | — | R+E+M |
| `LaserDuration` | read_int | `rulesmd.ini:23804` = 15（`[PrismShot]`） | 默认 `10`；Weapon | — | R+E+M |
| `LaserOuterSpread` | read_color_rgb | `rulesmd.ini:23803` = 0,0,0（`[PrismShot]`） | 默认 `0,0,0`；Weapon | — | R+E+M |
| `LaserInnerColor` | read_color_rgb | `rulesmd.ini:23940` = 255,0,0（`[LaserFire]`） | 默认 `0,0,0`；Weapon | — | R+E+M |
| `LaserOuterColor` | read_color_rgb | `rulesmd.ini:23941` = 0,0,0（`[LaserFire]`） | 默认 `0,0,0`；Weapon | — | R+E+M |
| `FireInTransport` | read_bool | `rulesmd.ini:22378` = no（`[TerrorBomb]`） | 默认 `yes`；Weapon | — | R+E+M |
| `IsLaser` | read_bool | `rulesmd.ini:23805` = true（`[PrismShot]`） | 默认 `no`；Weapon | — | R+E+M |
| `IsElectricBolt` | read_bool | `rulesmd.ini:23864` = true（`[ElectricBolt]`） | 默认 `no`；Weapon | — | R+E+M |
| `IsRadBeam` | read_bool | `rulesmd.ini:23766` = yes（`[NeutronRifle]`） | 默认 `no`；Weapon | — | R+E+M |
| `IsSonic` | read_bool | `rulesmd.ini:23688` = Yes（`[SonicZap]`） | 默认 `no`；Weapon | — | R+E+M |
| `IsMagBeam` | read_bool | `rulesmd.ini:24343` = yes（`[MagneticBeam]`） | 默认 `no`；Weapon | — | R+E+M |
| `IsRailgun` | read_bool | `rulesmd.ini:22640` = true（`[LtRail]`） | 已收录；Weapon | — | R+E+M |
| `IsLine` | read_bool | `rulesmd.ini:23292` = true（`[Flare]`） | 默认 `no`；Weapon | — | R+E+M |
| `AreaFire` | read_bool | `rulesmd.ini:23516` = yes（`[ChaosAttack]`） | 默认 `No`；Weapon | — | R+E+M |
| `Lobber` | read_bool | `rulesmd.ini:23462` = no（`[155mm]`） | 默认 `no`；Weapon | — | R+E+M |
| `Spawner` | read_bool | `rulesmd.ini:22599` = yes（`[CruiseLauncher]`） | 默认 `no`；Weapon | — | R+E+M |
| `LimboLaunch` | read_bool | `rulesmd.ini:23527` = yes（`[DroneJump]`） | 默认 `no`；Weapon | — | R+E+M |
| `DecloakToFire` | read_bool | `rulesmd.ini:22521` = no（`[SubTorpedo]`） | 默认 `yes`；Weapon | — | R+E+M |
| `RevealOnFire` | read_bool | `rulesmd.ini:23084` = no（`[AWP]`） | 默认 `yes`；Weapon | — | R+E+M |
| `AmbientDamage` | read_int | `rulesmd.ini:22633` = 150（`[LtRail]`） | 默认 `0`；Weapon | — | R+E+M |
| `AttachedParticleSystem` | read_string | `rulesmd.ini:22641` = SmallRailgunSys（`[LtRail]`） | 已收录；Weapon | — | R+E+M |
| `NeverUse` | read_bool | `rulesmd.ini:23622` = yes（`[VirtualScanner]`） | 默认 `no`；Weapon/Secondary | — | R+E+M |
| `TerrainFire` | read_bool | `rulesmd.ini:24161` = yes（`[TankMakeupKit]`） | 默认 `no`；Weapon | — | R+E+M |

## Warhead 字段

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Verses` | read_list | `rulesmd.ini:26424` = 100%,100%,100%,100%,80%,80%,100%,60...（`[SonicWarhead]`） | 默认 `100% repeated as necessary`；Warhead | — | R+E+M |
| `CellSpread` | read_float | `rulesmd.ini:26421` = .1（`[SonicWarhead]`） | 默认 `0`；Warhead | — | R+E+M |
| `PercentAtMax` | read_float | `rulesmd.ini:26422` = 1（`[SonicWarhead]`） | 默认 `100%`；Warhead | — | R+E+M |
| `CellInset` | read_float | `rulesmd.ini:27345` = 3（`[RadEruptionWarhead]`） | 已收录；Warhead | — | R+E+M |
| `Wall` | read_bool | `rulesmd.ini:12031` = yes（`[GAWALL]`） | 默认 `no`；Building†（弹头侧见 `[AP]`） | — | R+E+M |
| `Wood` | read_bool | `rulesmd.ini:26423` = yes（`[SonicWarhead]`） | 默认 `no`；Warhead | — | R+E+M |
| `InfDeath` | read_int | `rulesmd.ini:26426` = 3（`[SonicWarhead]`） | 默认 `0`；Warhead | — | R+E+M |
| `AnimList` | — | `rulesmd.ini:26441` = TWLT026,TWLT036,TWLT050,TWLT070,TWL...（`[TankOGas]`） | 已收录；Warhead | — | R+M |
| `ProneDamage` | read_double | `rulesmd.ini:26428` = 50%（`[SonicWarhead]`） | 默认 `100%`；General/Warhead | — | R+E+M |
| `Conventional` | read_bool | `rulesmd.ini:26555` = yes（`[HE]`） | 默认 `no`；Warhead | — | R+E+M |
| `Rocker` | read_bool | `rulesmd.ini:26427` = yes（`[SonicWarhead]`） | 默认 `no`；Warhead | — | R+E+M |
| `Sparky` | read_bool | `rulesmd.ini:26439` = no（`[TankOGas]`） | 默认 `no`；Warhead | — | R+E+M |
| `Bullets` | read_bool | `rulesmd.ini:26472` = yes（`[SA]`） | 默认 `0`；Warhead | — | R+E+M |
| `Deform` | read_double | `rulesmd.ini:26559` = 10%（`[HE]`） | 默认 `0`；warheads | — | R+E+M |
| `DeformThreshhold` | read_int | `rulesmd.ini:26560` = 300（`[HE]`） | 已收录；Warhead | — | R+E+M |
| `Fire` | read_bool | `rulesmd.ini:26444` = yes（`[TankOGas]`） | 默认 `no`；Warhead | — | R+E+M |
| `Bright` | read_bool | `rulesmd.ini:22487` = true（`[VulcanTower]`） | 默认 `no`；Weapon/Warhead | — | R+E+M |
| `PenetratesBunker` | read_bool | `rulesmd.ini:27099` = yes（`[Super]`） | 默认 `no`；Warhead | — | R+E+M |
| `Particle` | — | `rulesmd.ini:26985` = GasCloudSys（`[Gas]`） | 默认 `none`；Warhead | — | R+M |
| `Parasite` | read_bool | `rulesmd.ini:27137` = yes（`[Parasite]`） | 默认 `no`；Warhead | — | R+E+M |
| `Radiation` | read_bool | `rulesmd.ini:27330` = yes（`[RadBeamWarhead]`） | 默认 `no`；Warhead | — | R+E+M |
| `AffectsAllies` | read_bool | `rulesmd.ini:27175` = no（`[PsiPulse]`） | 已收录；Warhead | — | R+E+M |
| `MakesDisguise` | read_bool | `rulesmd.ini:27475` = yes（`[Snapshot]`） | 已收录；Warhead | — | R+E+M |
| `MindControl` | read_bool | `rulesmd.ini:27127` = yes（`[Controller]`） | 默认 `no`；Warhead | — | R+E+M |
| `EMEffect` | read_bool | `rulesmd.ini:26415` = yes（`[EMPuls]`） | 默认 `no`；Warhead | — | R+E+M |
| `Sonic` | read_bool | `rulesmd.ini:26429` = yes（`[SonicWarhead]`） | 默认 `no`；Warhead | — | R+E+M |
| `Poison` | read_bool | `rulesmd.ini:26995` = yes（`[VirusGas]`） | 默认 `no`；Warhead | — | R+E+M |
| `Temporal` | read_bool | `rulesmd.ini:27291` = yes（`[ChronoBeam]`） | 默认 `no`；Warhead | — | R+E+M |
| `Veinhole` | read_bool | `rulesmd.ini:27409` = yes（`[VeinholeWH]`） | 默认 `false`；Warhead | — | R+E+M |
| `NukeMaker` | read_bool | `rulesmd.ini:27253` = yes（`[NukeMaker]`） | 默认 `no`；Warhead | — | R+E+M |
| `IvanBomb` | read_bool | `rulesmd.ini:27186` = yes（`[IvanBomb]`） | 默认 `false`；Warhead | — | R+E+M |
| `ElectricAssault` | read_bool | `rulesmd.ini:27372` = yes（`[ElectricAssault]`） | 已收录；Warhead | — | R+E+M |
| `Culling` | read_bool | `rulesmd.ini:27150` = yes（`[ParasitePlus]`） | 默认 `false`；Warhead | — | R+E+M |
| `Paralyzes` | read_int | `rulesmd.ini:27151` = 32767（`[ParasitePlus]`） | 默认 `no`；Warhead | — | R+E+M |

## Projectile 字段

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Arcing` | read_bool | `rulesmd.ini:25447` = true（`[Cannon]`） | 默认 `no`；Projectile | — | R+E+M |
| `Inviso` | read_bool | `rulesmd.ini:25347` = yes（`[Invisible]`） | 默认 `no`；Projectile | — | R+E+M |
| `SubjectToCliffs` | read_bool | `rulesmd.ini:25388` = yes（`[InvisibleLow]`） | 默认 `no`；Projectile | — | R+E+M |
| `SubjectToElevation` | read_bool | `rulesmd.ini:25389` = yes（`[InvisibleLow]`） | 默认 `no`；Projectile | — | R+E+M |
| `SubjectToWalls` | read_bool | `rulesmd.ini:25390` = yes（`[InvisibleLow]`） | 默认 `no`；Projectile | — | R+E+M |
| `ROT` | read_int | `rulesmd.ini:5526` = 40（`[DNOA]`） | 默认 `0`；Projectile/Techno | — | R+E+M |
| `Arm` | read_int | `rulesmd.ini:25441` = 9999999（`[Null]`） | 默认 `0`；Projectile | — | R+E+M |
| `Ranged` | read_bool | `rulesmd.ini:25464` = yes（`[ChemMissile]`） | 默认 `no`；Projectile | — | R+E+M |
| `AG` | read_bool | `rulesmd.ini:25356` = yes（`[Invisible2]`） | 默认 `yes`；Projectile | — | R+E+M |
| `Proximity` | read_bool | `rulesmd.ini:25463` = yes（`[ChemMissile]`） | 默认 `no`；Projectile | — | R+E+M |
| `Elasticity` | read_double, read_double_bits | `artmd.ini:14987` = 0.0（`[DBRIS1LG]`） | 默认 `0.75`；Projectile | — | R+E+M |
| `Vertical` | read_bool | `rulesmd.ini:25382` = yes（`[InvisibleVertical]`） | 默认 `no`；Projectile | — | R+E+M |
| `High` | — | `rulesmd.ini:25772` = yes（`[Lobbed2]`） | 默认 `no`；Projectile | — | R+M |
| `Cluster` | read_int | `rulesmd.ini:25461` = 8（`[ChemMissile]`） | 默认 `1`；Projectile | — | R+E+M |
| `FlakScatter` | read_bool | `rulesmd.ini:25829` = yes（`[FlakProj]`） | 默认 `no`；Projectile | — | R+E+M |
| `Inaccurate` | read_bool | `rulesmd.ini:25828` = yes（`[FlakProj]`） | 默认 `no`；Projectile | — | R+E+M |
| `Airburst` | read_bool | `rulesmd.ini:25476` = yes（`[V3AirburstP]`） | 默认 `no`；Projectile | — | R+E+M |
| `AirburstWeapon` | — | `rulesmd.ini:25477` = V3Cluster（`[V3AirburstP]`） | 已收录；Projectile | — | R+M |
| `Bouncy` | read_bool | `rulesmd.ini:25764` = yes（`[Lobbed]`） | 默认 `no`；Projectile | — | R+E+M |
| `Dropping` | read_bool | `rulesmd.ini:25473` = yes（`[V3AirburstP]`） | 默认 `no`；Projectile | — | R+E+M |
| `Scalable` | read_bool | `rulesmd.ini:25757` = yes（`[MedusaProjectile]`） | 默认 `no`；Projectile | — | R+E+M |
| `ShrapnelCount` | read_int | `rulesmd.ini:25850` = 2（`[Electricbounce]`） | 默认 `0`；Projectile | — | R+E+M |
| `ShrapnelWeapon` | — | `rulesmd.ini:25849` = TeslaFragment（`[Electricbounce]`） | 默认 `none`；Projectile | — | R+M |
| `Rotates` | read_bool | `artmd.ini:14753` = yes（`[MEDUSA]`） | 默认 `no`；Projectile | — | R+E+M |

## `Verses` 的 11 项 Armor 位序

位序来自 VERA20K 源码注释：`src/rules/warhead_type.rs:15-16` 给出 `none, flak, plate, light, medium, heavy, wood, steel, concrete, special_1, special_2`；`warhead_type.rs:42-44` 再次给出 `0=none ... 10=special_2` 并说明默认 `[1.0; 11]`（引擎实现，不是零售默认）。零售样本用 `[SA]` 的 `Verses`（`rulesmd.ini:26469`，catalog 样本之一）：

| 位序 | Armor | `[SA]` 值 | 读法 |
| ---: | --- | ---: | --- |
| 0 | `none` | 100% | 第 1 项，按位对齐 |
| 1 | `flak` | 80% | 第 2 项，按位对齐 |
| 2 | `plate` | 80% | 第 3 项，按位对齐 |
| 3 | `light` | 50% | 第 4 项，按位对齐 |
| 4 | `medium` | 25% | 第 5 项，按位对齐 |
| 5 | `heavy` | 25% | 第 6 项，按位对齐 |
| 6 | `wood` | 75% | 第 7 项，按位对齐 |
| 7 | `steel` | 50% | 第 8 项，按位对齐 |
| 8 | `concrete` | 25% | 第 9 项，按位对齐 |
| 9 | `special_1` | 100% | 第 10 项，按位对齐 |
| 10 | `special_2` | 100% | 第 11 项，按位对齐 |

示例行（标记 `R+E+M`）：`Verses` | read_list | `rulesmd.ini:26469` = 100%,80%,80%,50%,25%,25%,75%,50%,25%,100%,100%（`[SA]`） | 默认 `100% repeated as necessary`；Warhead | — | R+E+M

注意：`Verses` 只能按位改值；插入/删除一项会让后续 Armor 全部错位。`0%`/`1%` 是 ModEnc 记录的特殊值（RA2/YR），不要按普通百分比外推。

## 扩展（engine_only，非原版）

以下键 `official_retail=false`，只有 VERA20K/Ares/Phobos 实现；**不得写成原版**。样本列没有零售行；`类型/读取器` 给出引擎调用点 `file:line`。

### Ares · Weapon

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `ApplyDamage` | read_ares_nullable_bool @ src/rules/weapon_type.rs:506 | —（零售无） | — | ares | E |
| `Beam.Color` | read_ares_nullable_color @ src/rules/ares_weapon.rs:279 | —（零售无） | — | ares | E |
| `Beam.Duration` | read_ares_int @ src/rules/ares_weapon.rs:274 | —（零售无） | — | ares | E |
| `Beam.IsHouseColor` | read_ares_bool @ src/rules/ares_weapon.rs:278 | —（零售无） | — | ares | E |
| `IsSingleColor` | read_ares_bool @ src/rules/weapon_type.rs:549 | —（零售无） | — | ares | E |
| `LaserThickness` | read_ares_int @ src/rules/ares_weapon.rs:307 | —（零售无） | — | ares | E |
| `ProjectileRange` | read_ares_leptons @ src/rules/weapon_type.rs:512 | —（零售无） | — | ares | E |
| `ROF.RandomDelay` | read_ares_partial_int_pair @ src/rules/ruleset/general.rs:3339 | —（零售无） | — | ares | E |
| `Wave.Color` | read_ares_nullable_coord3 @ src/rules/ares_weapon.rs:287 | —（零售无） | — | ares | E |

### 引擎未分类 · Weapon

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `Camera` | read_bool @ src/rules/weapon_type.rs:601 | —（零售无） | — | engine_unclassified | E |
| `DistributedWeaponFire` | read_bool @ src/rules/weapon_type.rs:579 | —（零售无） | — | engine_unclassified | E |
| `DrawBoltAsLaser` | read_bool @ src/rules/weapon_type.rs:611 | —（零售无） | — | engine_unclassified | E |
| `IonSensitive` | read_bool @ src/rules/weapon_type.rs:608 | —（零售无） | — | engine_unclassified | E |
| `NoMoneyNoTalk` | read_int @ src/rules/weapon_type.rs:645 | —（零售无） | — | engine_unclassified | E |
| `Supress` | read_bool @ src/rules/weapon_type.rs:600 | —（零售无） | — | engine_unclassified | E |

### Ares · Warhead

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AffectsEnemies` | read_ares_bool @ src/rules/ares_warhead.rs:105 | —（零售无） | — | ares | E |
| `AffectsOwner` | read_ares_nullable_bool @ src/rules/ares_warhead.rs:106 | —（零售无） | — | ares | E |
| `AllowZeroDamage` | read_ares_bool @ src/rules/ares_warhead.rs:459 | —（零售无） | — | ares | E |
| `CellSpread.MaxAffect` | read_ares_int @ src/rules/ares_warhead.rs:428 | —（零售无） | — | ares | E |
| `DamageAirThreshold` | read_ares_int @ src/rules/ares_warhead.rs:430 | —（零售无） | — | ares | E |
| `EMP.Duration` | read_ares_int @ src/rules/ares_warhead.rs:100 | —（零售无） | — | ares | E |
| `IronCurtain.Duration` | read_ares_int @ src/rules/ares_warhead.rs:405 | —（零售无） | — | ares | E |
| `KillDriver` | read_ares_bool @ src/rules/ares_warhead.rs:185 | —（零售无） | — | ares | E |
| `PreventScatter` | read_ares_bool @ src/rules/ares_warhead.rs:424 | —（零售无） | — | ares | E |
| `RelativeDamage` | read_ares_bool @ src/rules/ares_warhead.rs:444 | —（零售无） | — | ares | E |

### Phobos · Warhead

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AllowDamageOnSelf` | read_phobos_nullable_bool @ src/rules/warhead_type.rs:799 | —（零售无） | — | phobos | E |
| `ApplyPerTargetEffectsOnDetonate` | read_phobos_nullable_bool @ src/rules/warhead_type.rs:817 | —（零售无） | — | phobos | E |
| `DecloakDamagedTargets` | read_phobos_nullable_bool @ src/rules/warhead_type.rs:802 | —（零售无） | — | phobos | E |
| `MindControl.Anim` | read_phobos_nullable_with @ src/rules/warhead_type.rs:827 | —（零售无） | — | phobos | E |

### 引擎未分类 · Warhead

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AffectsAir` | read_bool @ src/rules/warhead_type.rs:812 | —（零售无） | — | engine_unclassified | E |
| `AffectsGround` | read_bool @ src/rules/warhead_type.rs:810 | —（零售无） | — | engine_unclassified | E |
| `AffectsNeutral` | read_bool @ src/rules/warhead_type.rs:731 | —（零售无） | — | engine_unclassified | E |
| `CLDisableRed` | read_bool @ src/rules/warhead_type.rs:757 | —（零售无） | — | engine_unclassified | E |
| `DeformDepth` | read_int @ src/rules/warhead_type.rs:740 | —（零售无） | — | engine_unclassified | E |
| `DeformRadius` | read_int @ src/rules/warhead_type.rs:741 | —（零售无） | — | engine_unclassified | E |
| `Webby` | read_bool @ src/rules/warhead_type.rs:464 | —（零售无） | — | engine_unclassified | E |
| `WebDuration` | read_int @ src/rules/warhead_type.rs:466 | —（零售无） | — | engine_unclassified | E |

### Ares · Projectile

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AAOnly` | read_ares_bool @ src/rules/phobos_airburst.rs:163 | —（零售无） | — | ares | E |
| `AirburstSpread` | read_ares_double_bits @ src/rules/ares_bullet_type.rs:104 | —（零售无） | — | ares | E |
| `AroundTarget` | read_ares_nullable_bool @ src/rules/ares_bullet_type.rs:109 | —（零售无） | — | ares | E |
| `BallisticScatter.Min` | read_ares_nullable_leptons @ src/rules/ares_bullet_type.rs:100 | —（零售无） | — | ares | E |
| `BallisticScatter.Max` | read_ares_nullable_leptons @ src/rules/ares_bullet_type.rs:102 | —（零售无） | — | ares | E |
| `RetargetAccuracy` | read_ares_double_bits @ src/rules/ares_bullet_type.rs:106 | —（零售无） | — | ares | E |
| `RetargetSelf` | read_ares_bool @ src/rules/ares_bullet_type.rs:108 | —（零售无） | — | ares | E |
| `Splits` | read_ares_bool @ src/rules/ares_bullet_type.rs:107 | —（零售无） | — | ares | E |
| `SubjectToBuildings` | read_ares_bool @ src/rules/ares_bullet_type.rs:94 | —（零售无） | — | ares | E |
| `SubjectToTrenches` | read_ares_bool @ src/rules/ares_bullet_type.rs:97 | —（零售无） | — | ares | E |

### 引擎未分类 · Projectile

| Key | 类型/读取器 | 官方零售样本（file:line） | ModEnc 默认/解释 | 扩展 | 标记 |
| --- | --- | --- | --- | --- | --- |
| `AV` | read_bool @ src/rules/projectile_type.rs:455 | —（零售无） | — | engine_unclassified | E |
| `Degenerates` | read_bool @ src/rules/projectile_type.rs:306 | —（零售无） | — | engine_unclassified | E |

## 注意

- 合并/共享键：`Damage`/`Warhead`/`Report` 的首个零售样本来自 `artmd.ini` 动画节；武器节实例见 `[M60]`（`rulesmd.ini:22923` `Damage=15`、`22928` `Warhead=SA`、`22929` `Report=GIAttack`）。`Speed` 的首个样本是 `[JumpjetControls]`，武器节实例见 `[M60]` `rulesmd.ini:22927` `Speed=100`。`Ammo` 同时是 TechnoType 字段。
- `Wall†`：catalog 与建筑 `[GAWALL]` 同名合并，表内样本是建筑节；弹头侧零售样本见 `[AP]` `rulesmd.ini:26797` `Wall=yes`（`Wood=yes` 在 `26798`）。引擎在 `src/rules/warhead_type.rs` 读取弹头 `Wall`。
- `Range`/`Speed` 在 catalog 是 `R+E+?`（无 ModEnc 页）；`Speed` 的 INI 值是 0–100 百分比，不是 leptons。`Range` 按格数写，引擎读取时再换算（见 01/硬约束 6）。
- `Report`/`Anim`/`High`/`AirburstWeapon`/`ShrapnelWeapon` 等在 catalog 是 `retail_only`（无 `.read_*` 命中）；E 缺失不等于引擎不读，表驱动/间接读取不在扫描内。
- 跨语境样本：`ROT` 取 `[DNOA]`（TechnoType 转向速率）、`Elasticity`/`Rotates` 取 `artmd.ini` 动画节；这些键在弹头/抛射体节也有出现，完整节列表见 catalog `retail.sections`。`Bright` 同时是 Weapon/Warhead，样本取武器节。`AAOnly` 的 catalog `extension=ares`，但首个 reader 在 `phobos_airburst.rs`。
- `Verses` 的 `[1.0; 11]` 默认来自引擎源码（`warhead_type.rs:44`），不是零售默认；ModEnc 的默认是 `100% repeated as necessary`。
- 样本只取 catalog 的 `retail.samples`（最多 5 条）；同一键在别的节另有出现，完整节列表见 catalog 的 `retail.sections`。
- `[Warheads]` 的 105 个数字键是 `kind=registry_index`，本页 0 行混入。
- 完整来源规则见 `data/reports/provenance-legend.md`；单位侧字段见 03。
- ModEnc 正文 Public Domain，引用/派生必须署名：ModEnc (https://modenc.renegadeprojects.com), content Public Domain。
