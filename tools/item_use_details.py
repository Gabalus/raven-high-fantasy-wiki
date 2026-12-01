"""Read acquisition and equipment facts for items with sparse tooltip data."""

from collections import defaultdict
import json
import re
import subprocess
from zipfile import ZipFile

from build_wiki_data import display
from item_exact_details import valoria_base_stats, valoria_tiers


LOOT_PATH = re.compile(r'data/(\w+)/loot_tables?/(chests|entities|archaeology|gameplay)/(.+)\.json')
LOOT_ITEM = re.compile(rb'"name"\s*:\s*"([a-z0-9_]+:[a-z0-9_./-]+)"')
TOOL_GROUPS = {
    'pickaxes': 'Pickaxe · mines stone and ores',
    'axes': 'Axe · chops wood',
    'shovels': 'Shovel · digs soft blocks',
    'hoes': 'Hoe · tills farmland',
    'swords': 'Sword · melee weapon',
    'bows': 'Bow · ranged weapon',
    'crossbows': 'Crossbow · ranged weapon',
    'shears': 'Shears · harvests shearable blocks and mobs',
    'fishing_rods': 'Fishing rod',
    'shields': 'Shield',
}
ARMOR_SLOTS = {'helmet': 'Head', 'chestplate': 'Chest', 'leggings': 'Legs', 'boots': 'Feet'}


def loot_tables(archives, packs, wanted):
    definitions = {}
    for jar in archives:
        for path in jar.namelist():
            if LOOT_PATH.fullmatch(path):
                definitions[path] = (jar, path)
    for pack in packs:
        if pack.is_dir():
            for path in (pack / 'data').rglob('*.json'):
                relative = path.relative_to(pack).as_posix()
                if LOOT_PATH.fullmatch(relative):
                    definitions[relative] = (None, path)
        else:
            with ZipFile(pack) as jar:
                for path in jar.namelist():
                    if LOOT_PATH.fullmatch(path):
                        definitions[path] = (None, jar.read(path))

    names = {id.encode(): id for id in wanted}
    sources = defaultdict(set)
    for path, (jar, member) in definitions.items():
        raw = jar.read(member) if jar else member if isinstance(member, bytes) else member.read_bytes()
        candidates = set(LOOT_ITEM.findall(raw)) & names.keys()
        if not candidates:
            continue
        try:
            table = json.loads(raw, strict=False)
        except (ValueError, UnicodeDecodeError):
            continue
        ns, kind, name = LOOT_PATH.fullmatch(path).groups()
        match_items(table.get('pools', []), candidates, sources, (ns, kind, name))
    return sources


def match_items(node, candidates, sources, source):
    if isinstance(node, dict):
        id = node.get('name')
        if node.get('type') in ('minecraft:item', 'item') and isinstance(id, str) and id.encode() in candidates:
            sources[id].add(source)
        for key in ('entries', 'children'):
            match_items(node.get(key, []), candidates, sources, source)
    elif isinstance(node, list):
        for entry in node:
            match_items(entry, candidates, sources, source)


def qualifying_items(tag, tags, seen):
    if tag in seen:
        return set()
    seen.add(tag)
    matches = set()
    for member in tags.get(tag, ()):
        if member.startswith('#'):
            subtag = member[1:]
            matches.update(qualifying_items(subtag if ':' in subtag else 'minecraft:' + subtag, tags, seen))
        else:
            matches.add(member if ':' in member else 'minecraft:' + member)
    return matches


def valoria_constructor_details(javap, archives, wanted, en, result):
    if javap is None:
        return
    target = 'com.idark.valoria.registries.ItemsRegistry'
    class_file = target.replace('.', '/') + '.class'
    jar = next((archive for archive in archives if class_file in archive.NameToInfo), None)
    if jar is None:
        return
    output = subprocess.run([str(javap), '-v', '-p', '-classpath', str(jar.filename), target],
                            check=True, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    tiers = valoria_tiers(javap, jar)
    main, bootstrap = output.split('\nBootstrapMethods:', 1)
    registrations = re.findall(r'// String ([a-z0-9_]+)\s+\d+: invokedynamic.*?// InvokeDynamic #(\d+):get:',
                               main[main.index('  public static void load('):], re.M)
    factories = {num: index for num, index in re.findall(
        r'^  (\d+): [^\n]+\n(?:[ ]+[^\n]*\n){0,3}[^\n]*?REF_invokeStatic [^\n]*?lambda\$load\$(\d+):',
        bootstrap, re.M)}
    methods = {index: body for index, body in re.findall(
        r'^  private static [^\n]+ lambda\$load\$(\d+)\(\);[\r\n]+(.*?)(?=\n  \S|\n})',
        main, re.M | re.S)}
    class_roles = {
        'BowItem': 'Bow · ranged weapon', 'CrossbowItem': 'Crossbow · ranged weapon',
        'KatanaItem': 'Katana · melee weapon', 'RapierItem': 'Rapier · melee weapon',
        'ScytheItem': 'Scythe · melee weapon', 'SpearItem': 'Spear · melee weapon',
        'HammerItem': 'Hammer', 'ShieldItem': 'Shield', 'SwordItem': 'Sword · melee weapon',
        'AxeItem': TOOL_GROUPS['axes'], 'PickaxeItem': TOOL_GROUPS['pickaxes'],
        'ShovelItem': TOOL_GROUPS['shovels'], 'HoeItem': TOOL_GROUPS['hoes'], 'MultiToolItem': 'Multi-tool',
    }
    for name, bootstrap_index in registrations:
        id = 'valoria:' + name
        if id not in wanted:
            continue
        body = methods.get(factories.get(bootstrap_index), '')
        if stats := valoria_base_stats(body, tiers):
            result[id]['stats'] = stats
        if 'EntityTypeRegistry.AQUARIUS_ARROW:' in body and ('ConfigurableBowItem' in body or 'ConfigurableCrossbow' in body):
            result[id]['effects'] = ['Fires Aquarius arrows that slow targets.']
        role = re.search(r'// class [\w/]+/(\w+Item)(?:\$Builder)?\b', body)
        if role and role[1] in class_roles:
            result[id]['native'] = [class_roles[role[1]]]
        slot = re.search(r'ArmorItem\$Type\.(HELMET|CHESTPLATE|LEGGINGS|BOOTS):', body)
        if slot:
            result[id]['requirements'] = ['Armor slot: ' + ARMOR_SLOTS[slot[1].lower()]]
        rarity = re.search(r'RarityRegistry\.([A-Z_]+):', body)
        if rarity:
            key = 'rarity.valoria_' + rarity[1].lower() + '.name'
            if key in en:
                result[id]['badges'] = [en[key]]


def equipment_facts(catalogue, tooltips, archives, packs, tags, dataset, en, javap=None):
    fields = ('stats', 'effects', 'requirements', 'setBonuses')
    wanted = {id for id in catalogue if not any(tooltips.get(id, {}).get(field) for field in fields)}
    wanted.update(item for item in catalogue if re.fullmatch(r'paladins:\w+_kite_shield', item))
    result = defaultdict(dict)
    valoria_constructor_details(javap, archives, wanted, en, result)

    for name, detail in TOOL_GROUPS.items():
        members = set()
        for ns in ('minecraft', 'c'):
            for tag in (name, f'tools/{name[:-1]}', f'tools/{name}'):
                members.update(qualifying_items(ns + ':' + tag, tags, set()))
        for id in members & wanted:
            if detail not in result[id].get('native', []):
                result[id].setdefault('native', []).append(detail)

    # A registered set with all four canonical pieces identifies the corresponding armor slots.
    sets = defaultdict(dict)
    for id, row in catalogue.items():
        if row['category'] != 'Armor':
            continue
        match = re.fullmatch(r'(.+)_(helmet|chestplate|leggings|boots)', id)
        if match:
            sets[match[1]][match[2]] = id
    for pieces in sets.values():
        if pieces.keys() == ARMOR_SLOTS.keys():
            for piece, id in pieces.items():
                if id in wanted:
                    result[id].setdefault('requirements', ['Armor slot: ' + ARMOR_SLOTS[piece]])

    loot = loot_tables(archives, packs, wanted)
    uses = defaultdict(set)
    sources = defaultdict(set)
    choices = dataset['choices']
    for row in dataset['recipes']:
        _, output, _, station, _, _, slots = row[:7]
        if output in wanted:
            sources[output].add(dataset['stations'][station])
        if output and output != 'minecraft:air':
            for index in set(slots):
                for id in choices[index]:
                    if id in wanted and id != output:
                        uses[id].add(output)
    for id in sorted(wanted):
        if id in loot:
            entries = []
            for ns, kind, name in sorted(loot[id])[:3]:
                key = ('entity.' + ns + '.' + name.replace('/', '.')) if kind == 'entities' else ''
                label = en.get(key, display(name.rsplit('/',1)[-1]))
                prefix = {'entities': 'Entity loot', 'chests': 'Chest loot',
                          'archaeology': 'Archaeology loot', 'gameplay': 'Gameplay loot'}[kind]
                entries.append(f'{prefix} · {label}')
            result[id]['obtain'] = list(dict.fromkeys(entries))
        if id in sources:
            result[id].setdefault('obtain', []).append('Recipe stations · ' + ' · '.join(sorted(sources[id])[:4]))
        if id in uses:
            product = set()
            for output in uses[id]:
                label = dataset['items'].get(output, [display(output)])[0]
                product.add(label)
            names = sorted(product, key=str.casefold)
            extra = f' and {len(names)-3} more' if len(names) > 3 else ''
            result[id].setdefault('native', []).append('Recipe ingredient for ' + ', '.join(names[:3]) + extra)
    documented_item_details(wanted - {id for id in wanted if result.get(id)}, en, result)
    for id, data in result.items():
        if data:
            tooltips.setdefault(id, {}).update(data)
    return wanted, {id for id in wanted if result.get(id)}

def documented_item_details(wanted, en, result):
    # These registrations use item code, embedded books, or mod systems outside the recipe manager.
    notes = {
        'aces_spell_utils:example_roar_ring': 'Example accessory registered by Ace’s Spell Utils.',
        'aces_spell_utils:example_staff': 'Example casting staff registered by Ace’s Spell Utils.',
        'aether_chronicles:moa_hammer': 'Handheld hammer from Aether Chronicles.',
        'alshanex_familiars:familiar_tome': 'In-game reference book for Alshanex’s Familiars.',
        'asterismarcanum:scroll_astral': 'Astral spell scroll. The spell carried by the stack determines its cast.',
        'bards_rpg:elder_guardian_harp_crossbow': 'Elder Guardian variant of the Bard harp crossbow.',
        'betterend:terminite_hammer_head': 'Terminite hammer-head component.',
        'betterend:thallasium_hammer_head': 'Thallasium hammer-head component.',
        'betternether:cincinnasite_hammer': 'Cincinnasite hammer from BetterNether.',
        'betternether:cincinnasite_hammer_diamond': 'Diamond-reinforced cincinnasite hammer from BetterNether.',
        'betternether:nether_ruby_hammer': 'Nether ruby hammer from BetterNether.',
        'block_factorys_bosses:crossbow_pirate_spawn_egg': 'Use to spawn a Crossbow Pirate.',
        'block_factorys_bosses:dragon_guard_sword_spawn_egg': 'Use to spawn the sword-wielding Dragon Guard.',
        'block_factorys_bosses:flaming_skeleton_guard_sword_spawn_egg': 'Use to spawn the sword-wielding Flaming Skeleton Guard.',
        'gtbcs_geomancy_plus:dummy_scroll_geo': 'Geomancy Plus dummy scroll registered for the mod’s scroll system.',
        'iceandfire:dread_queen_staff': 'Staff of the Dreaded Queen from Ice and Fire.',
        'iceandfire:fishing_spear': 'Fishing spear from Ice and Fire.',
        'iceandfire:lich_staff': 'Dread Lich Staff from Ice and Fire.',
        'iceandfire:tide_trident_inventory': 'Inventory model entry. See the Tide Trident for thrown-weapon stats.',
        'immersive_portals:portal_wand': 'Use to place and configure an Immersive Portals portal.',
        'irons_spellbooks:dev_staff': 'Development staff model from Iron’s Spells ’n Spellbooks.',
        'irons_spellbooks:spell_book': 'Spellbook. The available spells depend on the stack’s inscriptions.',
        'kobolds:kobold_iron_spear': 'Kobold iron spear.',
        'l2hostility:trait_adder_wand': 'L2 Hostility tool for adding mob traits.',
        'legendary_monsters:sharp_battle_axe': 'Battle axe from Legendary Monsters.',
        'legendary_monsters:sickle_of_harvest': 'Harvest sickle from Legendary Monsters.',
        'legendarysurvivaloverhaul:shield_container': 'Consumable container from Legendary Survival Overhaul.',
        'minecraft:copper_horse_armor': 'Armor for a horse.',
        'minecraft:copper_nautilus_armor': 'Armor for a nautilus.',
        'minecraft:copper_spear': 'Copper spear from the vanilla feature backport.',
        'minecraft:stone_spear': 'Stone spear from the vanilla feature backport.',
        'minecraft:wooden_spear': 'Wooden spear from the vanilla feature backport.',
        'pastel:mysterious_compass': en.get('advancements.pastel.open_mysterious_compass.description', '') + '.',
        'raven_core:gauntlet_rules': 'Rules for the Scorched Arena gauntlet.',
        'tempest_almanac:astral_staff': 'Astral casting staff from Tempest Almanac.',
        'vynxs_expansion:the_fracture_scroll': 'Lore scroll about the Fracture and the Ironforged Realm.',
        'waystones:bound_scroll': 'Warps to the Waystone bound to this scroll.',
        'witchery:curse_sigil_scroll': 'Curse sigil scroll used by Witchery’s sigil system.',
        'witchery:voodoo_sigil_scroll': 'Voodoo sigil scroll used by Witchery’s sigil system.',
        'yigd:death_scroll': 'When enabled, binds to your latest death location when crafted.',
    }
    for component in ('core', 'crystal', 'pommel', 'shaft'):
        text = en.get(f'jei.artificers_almanac.info.staff_{component}')
        if text:
            notes[f'artificers_almanac:staff_{component}'] = text
    for id, text in notes.items():
        if id in wanted and text:
            result[id].setdefault('native', []).append(text)
    for id in wanted:
        match = re.fullmatch(r'hazennstuff:(?:bishop_of_deceit|nameless_one|necromancer)_(helmet|chestplate|leggings)', id)
        if match:
            result[id].setdefault('requirements', ['Armor slot: ' + ARMOR_SLOTS[match[1]]])
