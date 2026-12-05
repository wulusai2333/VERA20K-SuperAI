# VERA20K-SuperAI legal notice

**Read this before you share, sell or fork VERA20K-SuperAI.**

VERA20K-SuperAI is copyrighted software. You may copy, change and share its code and
documentation only under the [GPLv3](LICENSE) and the [additional terms](#additional-terms) below.
The same licensing scheme as the VERA20K engine: GPLv3 plus a project legal notice.

> 中文摘要（便于快速理解，以英文正文为准）：本仓库自有代码与文档采用 **GPLv3 + 下列附加条款**；
> 不得商用、不得冒充 VERA20K 官方；`mod/`、`maps/` 是《尤里的复仇》粉丝衍生数据，版权归其权利人，
> 仅限非商业使用；本仓库不分发引擎源码，也不含任何原版美术/音频/影片。

- Distributing code in violation of the GPLv3 can terminate your rights under the license.
  Section 8 explains when those rights are reinstated.
- Willful copyright infringement on a commercial scale is a crime in most countries.
- Forks and paid builds may not present themselves as VERA20K or as an official VERA20K build;
  see [The VERA20K name](#the-vera20k-name).
- We report infringing copies to stores and hosts to get them taken down.
- Official VERA20K builds come only from the
  [releases page](https://github.com/YuriPlanet/vera20k/releases) and
  [vera20k.org](https://vera20k.org/). This repository ships no engine binary; anything calling
  itself an official SuperAI build must come from this repository's own releases.

## Commercial use of the code

**Do not use this code to make money or gain a commercial advantage.** We ask this of everyone
who uses any part of it, from a single script to the whole generator pipeline. It applies whether
you copy, modify, translate or compile the code, whatever you call your product and whoever runs
the servers.

- Do not sell or rent a build, fork, tool or plugin that contains the code.
- Do not put the code into a paid product, a commercial service or an internal tool used to run a
  business.
- Do not earn money from a product or service built with the code through ads, sponsorships,
  subscriptions, in-app purchases or paid access, even if the download itself is free.

Voluntary donations and payments for contributions made publicly available to the project are
welcome. For code licensed under the [GPLv3](LICENSE), the noncommercial policy above is a project
request. The GPLv3 permits commercial use and sale under its terms.

If you use this code commercially, we may decline requests for technical support or promotion
through official project channels. If you distribute our copyrighted code in violation of the
GPLv3, we may demand that you fix the violation or stop distributing the infringing version. One
example is selling a build without making its corresponding source available as section 6
requires. We may ask the store or host to remove the infringing copy. Where the law allows, we may
ask a court to stop the infringement and award damages.

## The VERA20K name

VERA20K™ is a trademark of Halvor Nikolai Rusten. The license lets you copy and change this code,
but it gives you no right to that name.

Without asking, you may:

- talk about VERA20K and VERA20K-SuperAI by name in news, reviews, videos, streams, guides and mod
  pages;
- share unchanged official builds free of charge;
- say truthfully that your project is based on or works with VERA20K, or is a fork of
  VERA20K-SuperAI.

Unless we agree in writing, you may not:

- call a changed version, fork or repack "VERA20K-SuperAI" or "Super AI", or give it a name, logo
  or icon that could be mistaken for VERA20K's or this project's;
- sell anything under those names;
- run a store listing, website, domain, social media account or game server that looks official;
- suggest that we, VERA20K's authors, or Electronic Arts made, endorse or support your version.

A fork must use its own name everywhere except in the copyright and license notices, which it must
keep. To ask for permission or report misuse,
[open an issue](https://github.com/wulusai2333/VERA20K-SuperAI/issues).

## Additional terms

Section 7 of the GPLv3 allows these terms, so breaking them breaks the license. They apply to code
whose copyright the VERA20K-SuperAI contributors hold and to code contributed after this notice
was added:

- You may not misrepresent where this code comes from. A changed version must be marked as changed
  and must not be presented as VERA20K-SuperAI or as an official build of it.
- The license grants no rights under trademark law, including to the VERA20K name.

## Online play

VERA20K's official lobby and relay servers are run by the VERA20K project, not by this repository.
The GPLv3 gives you the code, not access to those servers. Upstream's own rules apply to them:

- Don't sell access to them, or a build or service that connects to them, without written
  permission from the VERA20K project.
- Don't cheat, and don't attack or overload the servers.
- They may block any client, account or address that breaks those rules.

## Upstream VERA20K

This repository does not include VERA20K source code or documentation text. The engine, the map
format and the mod loader belong to the
[VERA20K project](https://github.com/YuriPlanet/vera20k), licensed under the GPLv3 plus
[its own additional terms](https://github.com/YuriPlanet/vera20k/blob/master/LEGAL.md).

- A local, gitignored snapshot under `.dsh/skills/ra2-yr-vera20k-ini/data/` is kept for reference
  only. It is not committed, not redistributed, and carries its own upstream license.
- Official VERA20K tools (`vera20k`, `asset`, `map_render.py`, `scale_map.py`) are invoked as
  external programs from your own installation. They are not copied into this repository.
- If any upstream code or documentation is ever vendored or ported here, it must keep its
  copyright and license notices and be marked as coming from VERA20K, as
  [Additional terms](#additional-terms) require.

VERA20K's own art, such as its logo, music, sound effects and maps, is licensed by the upstream
project under CC BY-NC-SA 4.0 unless a file says otherwise. This repository includes none of it.

## Fan data: mod/ and maps/

- `mod/` and `maps/` are fan-made derivative data for Yuri's Revenge. The game, its rules, artwork,
  audio and map format belong to Westwood Studios / Electronic Arts.
- The `.ini` files are plain-text rules data; the `.yrm` files are INI terrain and trigger data
  that reference artwork shipped with the game. The PNGs in `previews/` are renders of that game
  artwork made with the official tools — they are not original art of this project.
- No retail `.mix` archives, extracted retail data, artwork, audio or video are committed here.
  `data/` is local and gitignored.
- These files are provided for non-commercial fan use with a legitimately owned copy of the game.
  Do not sell them, and do not redistribute them as if they were original content.

The GPLv3 above covers this project's own code and documentation. It grants no rights to
Electronic Arts' game data, and the fan data is not relicensed by it.

## Game files

Players supply their own copy of Red Alert 2: Yuri's Revenge. Its retail files belong to Electronic
Arts and are distributed separately from this repository. Command & Conquer and Red Alert are
trademarks of Electronic Arts Inc. EA has not endorsed and does not support this product.
