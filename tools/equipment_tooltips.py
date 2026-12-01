"""Resolve equipment slots, combat handling and item effects from shipped pack data."""

from collections import defaultdict
import json
import math
import re
from zipfile import ZipFile

from build_wiki_data import display


SLOT_DEFINITION = re.compile(r'data/\w+/(?:curios/slots|accessories/slot)/([\w-]+)\.json')
WEAPON_DATA = re.compile(r'data/(\w+)/weapon_attributes/(.+)\.json')
SPELL_DATA = re.compile(r'data/(relics_rpgs|more_relics)/spell/(.+)\.json')
CLIMATE_DATA = re.compile(r'data/(\w+)/legendarysurvivaloverhaul/temperature/items/(.+)\.json')
RESOURCE_PATTERNS = (SLOT_DEFINITION, WEAPON_DATA, SPELL_DATA, CLIMATE_DATA)
SET_DATA = 'data/l2artifacts/data_maps/l2artifacts/set/artifact_sets.json'
LINEAR_DATA = 'data/l2artifacts/data_maps/l2artifacts/linear/linear.json'
RANKED_ARTIFACT = re.compile(r'l2artifacts:(.+)_(?:belt|body|bracelet|head|necklace)_[1-5]')
DYNAMIC_TOKEN = re.compile(r'%\d+\$[sdf]|%[sdf]|\{[^{}]+\}')


def resource_documents(archives, packs):
    for jar in archives:
        for path in jar.namelist():
            if path in (SET_DATA, LINEAR_DATA) or any(pattern.fullmatch(path) for pattern in RESOURCE_PATTERNS):
                yield path, jar.read(path)
    for pack in packs:
        if pack.is_dir():
            for path in (pack / 'data').rglob('*.json'):
                name = path.relative_to(pack).as_posix()
                if name in (SET_DATA, LINEAR_DATA) or any(pattern.fullmatch(name) for pattern in RESOURCE_PATTERNS):
                    yield name, path.read_bytes()
        else:
            with ZipFile(pack) as jar:
                yield from resource_documents([jar], [])


def equipment_sources(archives, packs):
    slots, weapons, relics, sets, linear, climate = set(), {}, {}, {}, {}, {}
    for path, raw in resource_documents(archives, packs):
        try:
            row = json.loads(raw.decode('utf-8-sig'), strict=False)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if match := SLOT_DEFINITION.fullmatch(path):
            slots.add(match[1])
        elif match := WEAPON_DATA.fullmatch(path):
            weapons[':'.join(match.groups())] = row
        elif match := SPELL_DATA.fullmatch(path):
            relics[':'.join(match.groups())] = row
        elif match := CLIMATE_DATA.fullmatch(path):
            climate[':'.join(match.groups())] = row
        elif path == SET_DATA:
            sets.update(row.get('values', {}))
        elif path == LINEAR_DATA:
            linear.update(row.get('values', {}))
    return slots, weapons, relics, sets, linear, climate


def read_equipment_tags(tags, slots, catalogue, en, add):
    def canonical(id):
        return id if ':' in id else 'minecraft:' + id

    def members(tag, visited):
        if tag in visited:
            return set()
        visited.add(tag)
        result = set()
        for value in tags.get(tag, ()):
            if value.startswith('#'):
                result.update(members(canonical(value[1:]), visited))
            elif canonical(value) in catalogue:
                result.add(canonical(value))
        return result

    label_by_item = defaultdict(set)
    for tag in tags:
        ns, slot = tag.split(':', 1)
        if ns in ('curios', 'accessories') and slot in slots:
            label = en.get(f'{ns}.identifier.{slot}', en.get(f'{ns}.slot.{slot}', display(slot)))
            for item in members(tag, set()):
                label_by_item[item].add(label)
    for item, labels in label_by_item.items():
        add(item, 'requirements', 'Accessory slot: ' + ' / '.join(sorted(labels, key=str.casefold)))
    for slot in ('head', 'chest', 'leg', 'foot'):
        for item in members(f'minecraft:{slot}_armor', set()):
            add(item, 'requirements', f'Armor slot: {dict(leg="Legs", foot="Feet").get(slot,slot.title())}')


def inherited_weapon(id, weapons, visited):
    if id in visited or id not in weapons:
        return {}
    row = weapons[id]
    parent = row.get('parent')
    inherited = inherited_weapon(parent, weapons, visited | {id}) if isinstance(parent, str) else {}
    own = row.get('attributes')
    return inherited | own if isinstance(own, dict) else inherited


def format_set_effect(effect, rank, en, linear):
    key = 'set_effect.' + effect.replace(':', '.')
    name = en.get(key, display(effect))
    description = en.get(key + '.desc', '')
    if description and not DYNAMIC_TOKEN.search(description):
        return f'{name}. {description.rstrip(":")}'
    known_params = {
        'l2artifacts:vampire_burn': [('vampire_burn_low', 1)],
        'l2artifacts:vampire_heal': [('vampire_heal_light', 1), ('vampire_heal_ratio', 100)],
        'l2artifacts:damocles': [('damocles', 100)],
    }
    attribute_effects = {
        'l2artifacts:archer_3': [('archer_3_attack', 'attack damage'), ('archer_3_bow', 'bow strength')],
        'l2artifacts:archer_5': [('archer_5_attack_speed', 'attack speed'), ('archer_5_crit_rate', 'critical hit rate')],
    }

    def rank_value(field):
        data = linear['l2artifacts:' + field]
        return data['base'] + (rank - 1) * data['slope']

    attributes = attribute_effects.get(effect)
    if attributes and all('l2artifacts:' + key in linear for key, _ in attributes):
        return name + '. ' + ' · '.join(f'{rank_value(key) * 100:+g}% {label}' for key, label in attributes)
    params = known_params.get(effect)
    if description and params and all('l2artifacts:' + key in linear for key, _ in params):
        values = tuple(math.floor(rank_value(field) * multiplier + 0.5) for field, multiplier in params)
        description = (description % values).replace('Whe sunlight', 'When sunlight')
        return f'{name}. {description}'
    return name


def relic_description(template, spell):
    passive = spell.get('passive', {})
    triggers = passive.get('triggers', [])
    impacts = [impact['action'] for impact in spell.get('impacts', []) if isinstance(impact.get('action'), dict)]
    chances = {t['chance'] for t in triggers if isinstance(t.get('chance'), (int, float))}
    values = {}
    if len(chances) == 1:
        values['trigger_chance'] = f'{next(iter(chances)) * 100:g}%'
    if isinstance(spell.get('range'), (int, float)):
        values['range'] = f'{spell["range"]:g}'
    cooldown = spell.get('cost', {}).get('cooldown', {}).get('duration')
    statuses = [impact['status_effect'] for impact in impacts if isinstance(impact.get('status_effect'), dict)]
    if len(statuses) == 1:
        values['effect_duration'] = f'{statuses[0].get("duration", 10):g}'
    text = re.sub(r'\{([^{}]+)\}', lambda match: values.get(match[1], match[0]), template)
    if DYNAMIC_TOKEN.search(text):
        # The installed spell can describe character-scaled effects without a fixed numerical outcome.
        text = re.sub(r'\{heal\}', 'an amount based on Healing Spell Power', text)
        text = re.sub(r'\{damage\}', 'damage based on Spell Power', text)
        text = re.sub(r' by \{effect\|[^{}]+\}', '', text)
    if DYNAMIC_TOKEN.search(text):
        text = ''
    if isinstance(cooldown, (int, float)) and cooldown > 0:
        text = (text + f' Cooldown {cooldown:g}s.').strip()
    return text


def add_equipment_sources(archives, packs, tags, catalogue, en, add):
    slots, weapons, relics, sets, linear, climate = equipment_sources(archives, packs)
    read_equipment_tags(tags, slots, catalogue, en, add)
    for id in catalogue:
        for field, label in (('cold_resistance', 'Cold-weather resistance'), ('heat_resistance', 'Hot-weather resistance'),
                             ('thermal_resistance', 'Thermal resistance'), ('temperature', 'Temperature modifier')):
            amount = climate.get(id, {}).get(field)
            if isinstance(amount, (int, float)) and amount:
                add(id, 'stats', f'{label}: {amount:+g}')
        handling = inherited_weapon(id, weapons, set())
        if handling.get('two_handed') is True:
            add(id, 'requirements', 'Two-handed weapon in Better Combat')
        if isinstance(reach := handling.get('attack_range'), (int, float)):
            add(id, 'stats', f'Better Combat reach: {reach:g} blocks')
        if match := RANKED_ARTIFACT.fullmatch(id):
            rank = int(id[-1])
            add(id, 'native', 'Set effects use the lowest rank among the pieces needed to activate them.')
            set_id = 'l2artifacts:' + match[1]
            for bonus in sets.get(set_id, {}).get('entries', []):
                count = bonus['count']
                effect = format_set_effect(bonus['effect'], rank, en, linear)
                add(id, 'setBonuses', f'{count} piece' + ('s' if count != 1 else '') + f' · {effect}')
        if id in relics:
            key = 'spell.' + id.replace(':', '.') + '.description'
            add(id, 'effects', relic_description(en.get(key, ''), relics[id]))

def add_vanilla_baselines(add):
    tool_tiers = {
        'wooden': (59, 2, 0), 'golden': (32, 12, 0), 'stone': (131, 4, 1),
        'iron': (250, 6, 2), 'diamond': (1561, 8, 3), 'netherite': (2031, 9, 4),
    }
    for material, (durability, speed, damage) in tool_tiers.items():
        for tool in ('sword', 'pickaxe', 'axe', 'shovel', 'hoe'):
            item = f'minecraft:{material}_{tool}'
            add(item, 'stats', f'Base durability: {durability}')
            if tool != 'sword':
                add(item, 'stats', f'Base mining speed: {speed}')
            if tool == 'sword':
                add(item, 'stats', f'Base attack damage: {4 + damage}')
                add(item, 'stats', 'Base attack speed: 1.6')
            elif tool == 'pickaxe':
                add(item, 'stats', f'Base attack damage: {2 + damage}')
                add(item, 'stats', 'Base attack speed: 1.2')

    armor_materials = {
        'leather': ((1, 3, 2, 1), 5, 0), 'golden': ((2, 5, 3, 1), 7, 0),
        'chainmail': ((2, 5, 4, 1), 15, 0), 'iron': ((2, 6, 5, 2), 15, 0),
        'diamond': ((3, 8, 6, 3), 33, 2), 'netherite': ((3, 8, 6, 3), 37, 3),
    }
    for material, (protection, factor, toughness) in armor_materials.items():
        for index, (part, slot, uses) in enumerate((
            ('helmet', 'Head', 11), ('chestplate', 'Chest', 16),
            ('leggings', 'Legs', 15), ('boots', 'Feet', 13),
        )):
            item = f'minecraft:{material}_{part}'
            add(item, 'requirements', f'Armor slot: {slot}')
            add(item, 'stats', f'Base durability: {uses * factor}')
            add(item, 'stats', f'Base armor: {protection[index]}')
            if toughness:
                add(item, 'stats', f'Base armor toughness: {toughness}')
            if material == 'netherite':
                add(item, 'stats', 'Base knockback resistance: 10%')
