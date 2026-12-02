WORLD GENESIS (code-checked). Build this campaign's world as ONE JSON object and nothing else (no prose, no code fence). The app's code validates it and stores it; anything that breaks a rule is sent back to you.
Era: {era} ({label}). Coin: {coin}. Governments: {governments}.
Levels, top to bottom (level key = label: allowed kinds; titles):
{levels}
Settlement sizes and the services each allows:
{sizes}
Breadth and depth:
- Name EVERY top-level land and EVERY realm of the known world (at least the minimum per level). Every realm gets a gov, a ruler office (title + npc id) and relations to the other realms (ally / rival / war / trade / vassal / overlord / neutral).
- The hero's HOME realm: every domain named, each with its holder office (title + npc id) and its house (a faction id like house:varn) when the era has noble houses.
- The hero's HOME domain: every settlement named, each with size, services, a ruler office, and its key places (inn or the era's equivalent, a market, ...) with their keepers as offices.
- Everything else (far domains and settlements) = a stub: {"id", "level", "kind", "parent", "name", "stub": true} only. The app fills a stub the first time the story goes there, then locks it.
Rules: ids are lowercase `prefix:slug` (country:, house:, city:, town:, village:, loc:, sect:, ... and npc: for people), unique; every place except a top-level land has a parent from a higher level; prices are the code's (do not write prices).
Shape:
{"era": "{era}", "home": "<settlement id where the hero starts>",
 "places": [{"id": "country:valdmark", "level": "realm", "kind": "kingdom", "parent": "continent:aster", "name": "Valdmark", "gov": "monarchy", "relations": {"country:ostmark": "rival"}},
  {"id": "village:fenwick", "level": "settlement", "kind": "village", "parent": "county:renn", "name": "Fenwick", "size": "village", "services": ["lodging", "meal", "market"]}],
 "offices": [{"place": "country:valdmark", "title": "King", "npc": "npc:aldric"}]}
The same npc ids go into NPCS.md cards. Brief: {brief}
