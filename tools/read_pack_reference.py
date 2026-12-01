"""Read recipe and tooltip definitions from an installed Raven profile."""

from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
from zipfile import ZipFile

from build_wiki_data import display
from equipment_tooltips import add_equipment_sources, add_vanilla_baselines


RECIPE = re.compile(r'data/([\w]+)/recipes?/(.+)\.json')
ITEM_TAG = re.compile(r'data/([\w]+)/tags/items?/(.+)\.json')
MOD_ID = re.compile(rb'^\s*modId\s*=\s*"([^"]+)"', re.M)
MOD_DECL = re.compile(rb'^\s*\[\[mods\]\]\s*$', re.M)


def documents(source):
    if source.is_dir():
        for path in (source / 'data').rglob('*.json'):
            yield path.relative_to(source).as_posix(), path.read_bytes()
    else:
        with ZipFile(source) as jar:
            for path in jar.namelist():
                if path.startswith('data/') and (RECIPE.fullmatch(path) or ITEM_TAG.fullmatch(path)):
                    yield path, jar.read(path)


def pack_order(game):
    for folder in (game / 'datapacks', game / 'config/openloader/data', game / 'config/paxi/datapacks'):
        if not folder.is_dir():
            continue
        packs = {p.name: p for p in folder.iterdir() if p.suffix.lower() == '.zip' or (p / 'data').is_dir()}
        order_file = folder.parent / 'datapack_load_order.json'
        order = json.loads(order_file.read_text())['loadOrder'] if order_file.is_file() else []
        names = sorted(packs.keys() - set(order), key=str.casefold)
        yield from (packs[name] for name in names + order if name in packs)


def read_data(game, vanilla):
    recipes, tags, mods = {}, defaultdict(list), {'minecraft', 'neoforge'}
    jars = sorted((game / 'mods').glob('*.jar'))
    for path in jars:
        with ZipFile(path) as jar:
            for file in ('META-INF/neoforge.mods.toml', 'META-INF/mods.toml'):
                if file in jar.NameToInfo:
                    for part in MOD_DECL.split(jar.read(file))[1:]:
                        match = MOD_ID.search(part)
                        if match:
                            mods.add(match[1].decode())
            if 'fabric.mod.json' in jar.NameToInfo:
                try:
                    mods.add(json.loads(jar.read('fabric.mod.json'))['id'])
                except (ValueError, KeyError):
                    pass
    for source in (vanilla, *jars, *pack_order(game)):
        for path, raw in documents(source):
            recipe, tag = RECIPE.fullmatch(path), ITEM_TAG.fullmatch(path)
            if not (recipe or tag):
                continue
            try:
                data = json.loads(raw.decode('utf-8-sig'), strict=False)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            if recipe:
                recipe_id = ':'.join(recipe.groups())
                recipes[recipe_id] = data
            elif isinstance(data.get('values'), list):
                key = ':'.join(tag.groups())
                if data.get('replace'):
                    tags[key].clear()
                entries = [v.get('id') if isinstance(v, dict) else v for v in data['values']]
                tags[key].extend(v for v in entries if isinstance(v, str))
    return recipes, tags, mods


def extract_recipes(game, vanilla):
    recipes, tags, mods = read_data(game, vanilla)
    unknown_conditions = Counter()

    def canonical(id):
        return id if ':' in id else 'minecraft:' + id

    @lru_cache(maxsize=None)
    def tag_items(key, parents=()):
        if key in parents:
            return []
        values = []
        for id in tags[key]:
            if id.startswith('#'):
                values.extend(tag_items(canonical(id[1:]), (*parents, key)))
            else:
                values.append(canonical(id))
        return list(dict.fromkeys(values))

    def condition(value):
        if not isinstance(value, dict):
            return True
        kind = value.get('type', value.get('condition', ''))
        kind = kind.split(':')[-1]
        if kind == 'mod_loaded':
            return value.get('modid', value.get('mod_id')) in mods
        if kind in ('false', 'true'):
            return kind == 'true'
        if kind == 'not':
            return not condition(value.get('value'))
        if kind in ('and', 'or'):
            test = all if kind == 'and' else any
            return test(map(condition, value.get('values', [])))
        if kind == 'tag_empty':
            return not tag_items(canonical(value.get('tag', '')))
        if kind in ('item_exists', 'item_registered'):
            space = canonical(value.get('item', '')).split(':', 1)[0]
            return space in mods or any(id.startswith(space + ':') for id in recipes)
        if kind:
            unknown_conditions[kind] += 1
        return True

    def options(value):
        if isinstance(value, str):
            if value.startswith('#'):
                return tag_items(canonical(value[1:]))
            return [canonical(value)]
        if isinstance(value, list):
            return [item for candidate in value for item in options(candidate)]
        if isinstance(value, dict):
            if 'tag' in value and isinstance(value['tag'], str):
                return tag_items(canonical(value['tag'].removeprefix('#')))
            for key in ('item', 'items', 'ingredient', 'id', 'base'):
                if key in value and not any(k in value for k in ('fluid', 'fluids', 'amount')):
                    return options(value[key])
            if 'children' in value and not value.get('type', '').endswith('difference'):
                return options(value['children'])
        return []

    def result_stack(value):
        if isinstance(value, str):
            return (canonical(value), 1)
        if not isinstance(value, dict) or 'amount' in value:
            return None
        id = value.get('id', value.get('item'))
        if isinstance(id, str) and not id.startswith('#'):
            return (canonical(id), value.get('count', 1))
        if isinstance(id, dict):
            return result_stack(id)
        return None

    def fluid_details(values, direction):
        lines = []
        for value in values:
            if not isinstance(value, dict) or not isinstance(value.get('amount'), (float, int)):
                continue
            id = value.get('fluid', value.get('fluids', value.get('id')))
            if not isinstance(id, str):
                continue
            name = display(id.removeprefix('#'))
            potion = value.get('components', {}).get('minecraft:potion_contents', {})
            if isinstance(potion, dict) and 'potion' in potion:
                name += f' ({display(potion["potion"])})'
            lines.append(f'{direction} {value["amount"]:g} mB {name}.')
        return lines

    for id, data in sorted(recipes.items()):
        recipe_type = data.get('type')
        if not isinstance(recipe_type, str):
            continue
        active_conditions = [test for key in ('neoforge:conditions', 'forge:conditions', 'fabric:load_conditions')
                             for test in data.get(key, [])]
        if not all(map(condition, active_conditions)):
            continue
        pattern, key = data.get('pattern'), data.get('key')
        if isinstance(pattern, list) and pattern and isinstance(key, dict) and all(isinstance(line, str) for line in pattern):
            width = max(map(len, pattern))
            inputs = [key.get(char) if char != ' ' else None for line in pattern for char in line.ljust(width)]
        else:
            inputs = []
            for field in ('template', 'base', 'addition', 'ingredient', 'ingredients', 'input', 'inputs',
                          'catalyst', 'tool', 'top', 'bottom'):
                value = data.get(field)
                if value is not None:
                    inputs.extend(value if field in ('ingredients', 'inputs') and isinstance(value, list) else [value])
        if not inputs:
            grid = data.get('grid')
            if isinstance(grid, list):
                inputs = grid
        results = []
        for field in ('result', 'results', 'output', 'outputs'):
            value = data.get(field)
            if value is not None:
                results.extend(value if isinstance(value, list) else [value])
        stacks = list(dict.fromkeys(stack for value in results if (stack := result_stack(value))))
        notes = fluid_details(inputs + [data.get('fluid'), data.get('base_fluid')], 'Input') + fluid_details(results, 'Output')
        if isinstance(data.get('level'), int):
            notes.append(f'Recipe level {data["level"]}.')
        if data.get('heat_requirement') in ('heated', 'superheated'):
            notes.append(f'Requires a {data["heat_requirement"]} Basin.')
        if unknown_conditions and any(test.get('type', '').split(':')[-1] in unknown_conditions for test in active_conditions if isinstance(test, dict)):
            notes.append('Availability depends on a mod or data-pack condition.')
        counts = [value.get('count', 1) if isinstance(value, dict) else 1 for value in inputs]
        yield {'id': id, 'type': canonical(recipe_type), 'data': data,
               'slots': [options(value) for value in inputs], 'quantities': counts, 'outputs': stacks, 'notes': notes}


def tooltip_language(catalogue, en):
    localized = defaultdict(list)
    suffix = re.compile(r'(?:[._](?:tooltip|desc|description|lore|hint|effect|ability|passive|active|usage|info))\d*(?:[._].*)?$', re.I)
    substitutions = re.compile(r'%(?:\d+\$)?(?:[+-]?\d*(?:\.\d+)?[dfs])|\{\d+\}')
    for key, value in en.items():
        if not isinstance(value, str) or not value.strip() or substitutions.search(value):
            continue
        match = suffix.search(key)
        if match:
            name = key[:match.start()]
            localized[name].append((key, value.replace('%%', '%')))
    for id in catalogue:
        ns, item = id.split(':')
        keys = [f'{prefix}.{ns}.{name}' for prefix in ('item', 'block', 'tooltip', 'description', 'curio', 'item_desc')
                for name in (item, item.replace('/', '.'), item.replace('_', '') + 'sworditem')]
        keys += [f'{ns}.{item}', f'{ns}.tooltip.{item}', f'{ns}.item.{item}']
        keys.append(f'item.{ns}.{item}.nitrogen_internals')
        options = [record for key in dict.fromkeys(keys) for record in localized.get(key, [])]
        values = [value for _, value in sorted(options)]
        lore = en.get(f'lore.item.{ns}.{item}')
        if lore and not substitutions.search(lore):
            values.append(lore)
        yield id, list(dict.fromkeys(values))

def configured_tooltips(game, catalogue, en, recipe_counts, archives, tags, mods, *, server_celestial=None):
    config = game / 'config'
    data = defaultdict(lambda: defaultdict(list))

    def config_json(name):
        path = config / name
        return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}

    def add(id, field, value):
        if id in catalogue and value and value not in data[id][field]:
            data[id][field].append(value)

    def add_attributes(id, entries):
        for row in entries:
            if not isinstance(row, dict):
                continue
            attr = row.get('attribute', row.get('id'))
            amount = row.get('amount', row.get('value'))
            operation = str(row.get('operation', '')).lower()
            if isinstance(attr, str) and isinstance(amount, (int, float)):
                name = en.get('attribute.name.' + attr.split(':')[-1],
                              display(attr.split(':')[-1].removeprefix('generic.')))
                value = f'{amount*100:+g}%' if 'multiplied' in operation or 'multiply' in operation else f'{amount:+g}'
                add(id, 'stats', f'{value} {name}')

    for id, entries in config_json('raven_core/attribute_overrides.json').items():
        add_attributes(id, entries)
    for id, skill in config_json('raven_core/weapon_skills.json').get('overrides', {}).items():
        if isinstance(skill, str) and ':' in skill:
            add(id, 'effects', f'Weapon skill: {display(skill)}')
    equipment_configs = sorted(config.glob('*/equipment*.json'))
    equipment_configs += [config / name for name in ('additional_rpg_jewelry/items_v2.json',
                                                       'relics/items_v2.json', 'more_relics/items.json',
                                                       'paladins/shields.json', 'arsenal/shields.json')]
    for file in equipment_configs:
        ns = file.parent.name
        for group, records in config_json(file.relative_to(config)).items():
            if not isinstance(records, dict):
                continue
            for key, stats in records.items():
                if not isinstance(stats, dict):
                    continue
                id = key if ':' in key else f'{ns}:{key}'
                if group == 'armor_sets':
                    for slot in ('head', 'chest', 'legs', 'feet'):
                        attributes = stats.get(slot, {})
                        piece = f'{id}_{slot}'
                        for label, amount in (('Armor', attributes.get('armor')), ('Armor Toughness', stats.get('armor_toughness')),
                                              ('Knockback Resistance', stats.get('knockback_resistance'))):
                            if isinstance(amount, (int, float)) and amount:
                                add(piece, 'stats', f'+{amount:g} {label}')
                        if attributes:
                            add(piece, 'requirements', 'Armor slot: ' + slot.title())
                        add_attributes(piece, attributes.get('attributes', []))
                    continue
                add_attributes(id, stats.get('attributes', []))
                if group == 'shields' and isinstance(stats.get('durability'), int):
                    add(id, 'stats', f'Base durability: {stats["durability"]}')
                conditional = stats.get('conditional_attributes', {})
                if conditional.get('required_mod') in mods:
                    add_attributes(id, conditional.get('attributes', []))
                for field, label in (('attack_damage', 'Attack damage modifier'), ('attack_speed', 'Attack speed modifier'),
                                     ('damage', 'Base projectile damage'), ('pull_time_bonus', 'Pull-time modifier'),
                                     ('velocity_bonus', 'Velocity modifier')):
                    amount = stats.get(field)
                    if isinstance(amount, (int, float)) and amount:
                        add(id, 'stats', f'{amount:g} {label}')
    add_equipment_sources(archives, pack_order(game), tags, catalogue, en, add)
    add_vanilla_baselines(add)
    for id, text in tooltip_language(catalogue, en):
        for line in text:
            label = 'requirements' if re.search(r'\b(?:requires?|minimum level|aptitude)\b', line, re.I) else 'effects'
            add(id, label, line)
    dawn = config / 'simplyswords/unique_effects.toml'
    if dawn.is_file():
        tuning = tomllib.loads(dawn.read_text(encoding='utf-8-sig')).get('dawnquiver', {})
        for n, value in ((2, round(tuning['passiveChorusChance'] * 100)), (3, tuning['maxChorus']),
                         (5, f'{tuning["quickCooldown"]/20:g}'), (6, f'{tuning["piercingCooldown"]/20:g}'),
                         (7, f'{tuning["cooldown"]/20:g}')):
            key = f'item.simplyswords.dawnquiversworditem.tooltip{n}'
            if key in en:
                add('simplyswords:dawnquiver', 'effects', en[key] % value)
    add('celestial_artifacts:fang_necklace', 'stats', '+10% Attack Speed')
    for id, count in recipe_counts.items():
        if id in catalogue:
            data[id]['recipes'] = count
    add('celestial_artifacts:fang_necklace', 'effects', 'Deals bonus damage against armored targets and can poison targets on hit.')
    add('celestial_artifacts:sands_talisman', 'effects', 'Deals bonus damage in hot biomes and increases experience gained.')
    if server_celestial:
        celestial = tomllib.loads(server_celestial.read_text(encoding='utf-8-sig'))
        charm, necklace = celestial['charm'], celestial['necklace']
        add('celestial_artifacts:sands_talisman', 'stats',
            f'+{charm["sandsTalismanDamageBonus"] * 100:g}% damage in hot biomes')
        add('celestial_artifacts:sands_talisman', 'stats', f'+{charm["sandsTalismanExpBonus"] * 100:g}% experience')
        add('celestial_artifacts:fang_necklace', 'stats', f'+{necklace["fangNecklaceDamageBonus"] * 100:g}% damage against armored targets')
        add('celestial_artifacts:fang_necklace', 'effects',
            f'{necklace["fangNecklacePoisonChance"] * 100:g}% chance on hit to apply poison for {necklace["fangNecklacePoisonDuration"]:g}s.')
        add('celestial_artifacts:treasure_hunter_necklace', 'effects',
            f'{necklace["treasureHunterNecklaceChance"] * 100:g}% chance while fishing in eligible biomes to catch structure loot. '
            f'Cooldown {necklace["treasureHunterNecklaceCoolDown"] / 20:g}s.')
    else:
        add('celestial_artifacts:sands_talisman', 'native', 'Mod defaults: +30% damage in hot biomes and +50% experience.')
    return dict(data)
