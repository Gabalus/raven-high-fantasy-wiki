"""Base equipment values from the shipped registries and active server configuration."""

import json
import re
import subprocess

from read_pack_reference import tomllib


# Registry values for the installed BetterEnd 21.0.40, BetterNether 21.0.31,
# L2 Complements 3.1.3, and Ice and Fire CE 2.2.2.
MATERIALS = {
    'betterend': {
        'thallasium': (320, 7), 'terminite': (1230, 8.5), 'aeternium': (2196, 10),
    },
    'betternether': {
        'cincinnasite': (512, 6.2), 'cincinnasite_diamond': (2061, 8.2),
        'nether_ruby': (2561, 7.1), 'flaming_ruby': (2861, 10.4),
    },
    'l2complements': {
        'totemic_gold': (1000, 12), 'poseidite': (1500, 8), 'shulkerate': (4000, 8),
        'sculkium': (2000, 8), 'eternium': (9999, 8),
    },
    'iceandfire': {
        'copper': (300, 3), 'silver': (460, 11), 'dragonbone': (1660, 10),
    },
    'celestial_core': {
        'ocean': (1200, 8), 'sakura': (260, 8), 'virtual_gold': (1200, 12),
    },
    'legendary_monsters': {
        'enderitium': (2450, 9),
    },
    'tempest_almanac': {
        'astralite': (1900, 8.5),
    },
    'kobolds': {
        'kobold_iron': (1028, 5),
    },
}
TOOLS = ('axe', 'hoe', 'pickaxe', 'shovel', 'sword')
ARMOR_DURABILITY = {'HELMET': 11, 'CHESTPLATE': 16, 'LEGGINGS': 15, 'BOOTS': 13}
VANILLA_TIERS = {
    'WOOD': (59, 2), 'STONE': (131, 4), 'IRON': (250, 6),
    'GOLD': (32, 12), 'DIAMOND': (1561, 8), 'NETHERITE': (2031, 9),
}


def jvm_number(line):
    if match := re.search(r'\b[ifd]const_(m1|[0-5])\b', line):
        return -1 if match[1] == 'm1' else int(match[1])
    if match := re.search(r'\b(?:bipush|sipush)\s+(-?\d+)\b', line):
        return int(match[1])
    if match := re.search(r'// (?:int|float|double|long) (-?\d+(?:\.\d+)?)', line):
        return float(match[1])
    return None


def valoria_tiers(javap, jar):
    classes = ('com.idark.valoria.registries.ItemTierRegistry', 'com.idark.valoria.registries.item.ToolStats')
    output = subprocess.run([str(javap), '-c', '-p', '-classpath', str(jar.filename), *classes],
                            check=True, capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    tier_class, stats_class = output.split('Compiled from "ToolStats.java"', 1)
    blocks = re.findall(r'// String [a-z0-9_]+\n(.+?)// Field ([A-Z_]+):Lnet/minecraft/world/item/Tier;',
                        tier_class.split('  static {};', 1)[-1], re.S)
    tiers = {}
    for body, tier in blocks:
        if 'Method tier:(Ljava/lang/String;ILnet/minecraft/tags/TagKey;IFFI' not in body:
            continue
        constants = [n for line in body.splitlines() if (n := jvm_number(line)) is not None]
        if len(constants) == 5:
            _, uses, speed, bonus, _ = constants
            tiers[tier] = (uses, speed, bonus)
    tool_stats = {}
    lines = stats_class.splitlines()
    for i, line in enumerate(lines):
        match = re.search(r'putstatic .*// Field (\w+):Lcom/idark/valoria/registries/item/ToolStats;', line)
        if match and i >= 3 and '"<init>":(FF)V' in lines[i-1]:
            damage, speed = jvm_number(lines[i-3]), jvm_number(lines[i-2])
            if damage is not None and speed is not None:
                tool_stats[match[1]] = (damage, speed)
    return tiers, tool_stats


def valoria_base_stats(body, tier_data):
    tiers, tool_stats = tier_data
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if '.durability:(I)' in line and i:
            if value := jvm_number(lines[i-1]):
                return [f'Base durability: {value:g}']
            slot = re.search(r'ArmorItem\$Type\.([A-Z]+):', body)
            if '.getDurability:(I)I' in lines[i-1] and i >= 2 and slot and slot[1] in ARMOR_DURABILITY:
                if factor := jvm_number(lines[i-2]):
                    return [f'Base durability: {factor * ARMOR_DURABILITY[slot[1]]:g}']
            return []
    match = re.search(r'(ItemTierRegistry|Tiers)\.([A-Z_]+):Lnet/minecraft/world/item/Tier', body)
    if not match:
        match = re.search(r'/Tiers\.([A-Z_]+):Lnet/minecraft/world/item/Tiers;', body)
        found = VANILLA_TIERS.get(match[1]) if match else None
    else:
        found = (tiers if match[1] == 'ItemTierRegistry' else VANILLA_TIERS).get(match[2])
    if not found or not re.search(r'/((?:\w+)?(?:Axe|Hoe|Pickaxe|Shovel|Sword|Katana|Rapier|Scythe|Spear|Hammer|MultiTool))(?:Item|\$Builder)?\b', body):
        return []
    uses, speed, *damage_bonus = found
    out = [f'Base durability: {uses:g}']
    if re.search(r'class \S*(?:Axe|Hoe|Pickaxe|Shovel|MultiTool)(?:Item)?\b', body):
        out.append(f'Material mining speed: {speed:g}')
    param = re.search(r'ToolStats\.(\w+):Lcom/idark/valoria/registries/item/ToolStats;', body)
    standard_damage = re.search(r'(ValoriaSword|ValoriaPickaxe)\."<init>":\(Lnet/minecraft/world/item/Tier;FF', body)
    if damage_bonus and param and param[1] in tool_stats and standard_damage:
        damage, attack_speed = tool_stats[param[1]]
        if standard_damage[1] == 'ValoriaPickaxe':
            damage = int(damage)
        out.extend((f'Base attack damage: {1 + damage_bonus[0] + damage:g}',
                    f'Base attack speed: {4 + attack_speed:g}'))
    return out


def add_exact_details(tooltips, catalogue, en, server_config):
    def add(id, field, line):
        if id in catalogue and line:
            entries = tooltips.setdefault(id, {}).setdefault(field, [])
            if line not in entries:
                entries.append(line)

    for ns, tiers in MATERIALS.items():
        for material, (uses, speed) in tiers.items():
            for kind in TOOLS:
                id = f'{ns}:{material}_{kind}'
                add(id, 'stats', f'Base durability: {uses}')
                if kind != 'sword':
                    add(id, 'stats', f'Material mining speed: {speed:g}')
                if ns == 'l2complements':
                    family = 'totemic' if material == 'totemic_gold' else material
                    add(id, 'effects', en.get('l2complements.tooltip.tool.' + family + '_tool'))
                if ns == 'celestial_core' and material == 'ocean' and kind != 'sword':
                    add(id, 'effects', 'Ignores the underwater mining-speed penalty.')
                if ns == 'betternether' and material == 'cincinnasite_diamond':
                    braced = f'{ns}:cincinnasite_{kind}_diamond'
                    add(braced, 'stats', f'Base durability: {uses}')
                    if kind != 'sword':
                        add(braced, 'stats', f'Material mining speed: {speed:g}')

    for slot, uses in ARMOR_DURABILITY.items():
        piece = slot.lower()
        add(f'alshanex_familiars:familiar_{piece}', 'stats', '+125 maximum mana')
        add(f'aether_chronicles:cloudmancer_{piece}', 'stats', '+125 maximum mana')
        add(f'aether_chronicles:cloudmancer_{piece}', 'stats', '+10% Aether spell power')
        for set_name in ('blademaster', 'summoner'):
            add(f'ess_requiem:{set_name}_{piece}', 'stats', f'Base durability: {uses * 37}')

    for id in catalogue:
        if re.fullmatch(r'betterend:(?:aeternium|terminite|thallasium)_(?:(?:axe|hammer|hoe|pickaxe|shovel)_head|sword_(?:blade|handle))', id):
            add(id, 'native', 'Crafting component. Durability and combat stats belong to the assembled tool.')

    for name in ('diffusion_wand', 'hellfire_wand', 'winterstorm_wand'):
        add('l2complements:' + name, 'effects', en.get('l2complements.tooltip.misc.' + name))

    for variant in ('fire', 'ice', 'lightning'):
        id = f'iceandfire:dragonbone_sword_{variant}'
        add(id, 'stats', 'Base durability: 2000')
    for key, uses in (
        ('minecraft:shield', 336), ('minecraft:bow', 384), ('minecraft:crossbow', 465),
        ('minecraft:mace', 500), ('minecraft:fishing_rod', 64), ('minecraft:shears', 238),
        ('iceandfire:dread_sword', 100), ('iceandfire:dread_knight_sword', 1200),
        ('legendary_monsters:shulker_shield', 450), ('legendary_monsters:frostbitten_shield', 350),
    ):
        add(key, 'stats', f'Base durability: {uses}')

    for id, effects in {
        'minecraft:mace': 'A falling smash gains damage as fall distance increases. A successful smash cancels the wielder’s fall damage.',
        'minecraft:crossbow': 'Load a projectile before firing. The crossbow can hold its charged shot for later.',
        'minecraft:spyglass': 'Hold use to zoom in.',
        'minecraft:compass': 'Points to world spawn in the Overworld. A lodestone-bound compass points to its lodestone.',
        'minecraft:recovery_compass': 'Points to your last death location while you are in the same dimension.',
        'minecraft:armor_stand': 'Displays equipped armor.',
        'minecraft:wolf_armor': 'Absorbs damage for a tamed wolf. Repair the armor with armadillo scutes.',
    }.items():
        add(id, 'effects', effects)

    for id in catalogue:
        if re.fullmatch(r'minecraft:[a-z_]+_armor_trim_smithing_template', id):
            add(id, 'effects', 'Applies a cosmetic trim to armor at a Smithing Table when combined with a trim material.')
    add('minecraft:mace', 'stats', 'Base attack damage: 6')
    add('minecraft:mace', 'stats', 'Base attack speed: 0.6')
    for material, armor in (('leather', 3), ('iron', 5), ('golden', 7), ('diamond', 11)):
        add(f'minecraft:{material}_horse_armor', 'stats', f'Armor for the horse: {armor}')

    for type_id, name in {
        'boots': 'boots', 'bow': 'bows', 'chestplate': 'chestplates', 'fishing': 'fishing rods',
        'helmet': 'helmets', 'leggings': 'leggings', 'pickaxe': 'pickaxes', 'weapon': 'weapons',
    }.items():
        add(f'apothic_enchanting:{type_id}_tome', 'effects',
            f'Enchant this tome at an Enchanting Table to roll enchantments for {name}.')
    add('apothic_enchanting:other_tome', 'effects',
        'Rolls enchantments for equipment outside the dedicated tome categories when used at an Enchanting Table.')
    for tome in ('scrap_tome', 'improved_scrap_tome', 'extraction_tome'):
        add('apothic_enchanting:' + tome, 'effects', en.get('info.apothic_enchanting.' + tome))
        add('apothic_enchanting:' + tome, 'effects', en.get('info.apothic_enchanting.' + tome + '2'))
    for tool, enchantment in {
        'pickaxe': 'Silk Touch', 'axe': 'Efficiency VI', 'shovel': 'Efficiency VI', 'sword': 'Sharpness VI',
        'hoe': 'Fortune IV', 'bow': 'Power VI', 'crossbow': 'Quick Charge IV', 'shears': 'Efficiency VI',
    }.items():
        add('pastel:bedrock_' + tool, 'effects', f'Comes with {enchantment}.')
    add('pastel:exchanging_staff', 'effects', 'Swaps connected blocks for a selected replacement block.')
    add('legendary_monsters:shulker_shield', 'effects', 'Blocking has a 60% chance to inflict Levitation on an enemy.')
    add('waystones:blank_scroll', 'effects', en.get('tooltip.waystones.blank_scroll'))
    add('artificers_almanac:unidentified_scroll', 'effects', 'Identify at an Arcane Lectern or read it unidentified.')

    if server_config is None:
        return
    ice = server_config / 'iaf-common.json'
    if ice.is_file():
        ice_config = json.loads(ice.read_text(encoding='utf-8-sig'))
        group, abilities = ice_config['armors'], ice_config['tools']
        for variant in ('fire', 'ice', 'lightning'):
            for tool in TOOLS:
                add(f'iceandfire:dragonsteel_{variant}_{tool}', 'stats',
                    f'Base durability: {group["dragonSteelBaseDurability"]:g}')
        if abilities['dragonFireAbility']:
            add('iceandfire:dragonbone_sword_fire', 'effects',
                f'Ignites a target for {abilities["dragonBloodFireDuration"]:g} seconds on hit.')
        if abilities['dragonIceAbility']:
            add('iceandfire:dragonbone_sword_ice', 'effects',
                f'Freezes a target for {abilities["dragonBloodFrozenDuration"] / 20:g} seconds on hit.')
    l2 = server_config / 'l2complements-server.toml'
    if l2.is_file():
        groups = tomllib.loads(l2.read_text(encoding='utf-8-sig'))
        damage = next((block['hellfireWandDamage'] for block in groups.values()
                       if isinstance(block, dict) and 'hellfireWandDamage' in block), None)
        if damage is not None:
            add('l2complements:hellfire_wand', 'stats', f'Fire-ring damage: {damage:g}')
    celestial = server_config / 'celestial_core-server.toml'
    if celestial.is_file():
        groups = tomllib.loads(celestial.read_text(encoding='utf-8-sig'))
        for config in groups.values():
            if not isinstance(config, dict):
                continue
            if 'sakuraToolRecoveryTime' in config:
                duration = config['sakuraToolRecoveryTime']
                for tool in TOOLS:
                    add(f'celestial_core:sakura_{tool}', 'effects', f'Restores 1 durability every {duration:g} seconds.')
            if 'virtualGoldToolPerAdd' in config:
                bonus = config['virtualGoldToolPerAdd'] * 100
                for tool in TOOLS:
                    add(f'celestial_core:virtual_gold_{tool}', 'effects',
                        f'Each enchantment adds {bonus:g}% attack damage and mining speed.')
    raven = server_config / 'raven_core.json5'
    if raven.is_file():
        data = raven.read_text(encoding='utf-8-sig')
        for prefix, field in (('', 'healthPotionRestore'), ('greater_', 'greaterHealthPotionRestore'),
                              ('superior_', 'superiorHealthPotionRestore')):
            if match := re.search(r'"' + field + r'"\s*:\s*(\d+(?:\.\d+)?)', data):
                amount = float(match[1])
                add(f'raven_core:{prefix}potion_of_healing', 'effects',
                    f'Restores up to {amount:g} health ({amount / 2:g} hearts) when drunk.')

def registered_durabilities(javap, models, catalogue, tooltips):
    """Match item registration suppliers to explicit durability calls without loading the game."""
    if javap is None:
        return
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor

    jars = defaultdict(dict)
    for id in catalogue:
        tooltip = tooltips.get(id, {})
        if not tooltip.get('obtain') or any(tooltip.get(k) for k in ('stats', 'effects', 'setBonuses')):
            continue
        ns, name = id.split(':', 1)
        if entry := models.get(f'{ns}:item/{name}'):
            jars[entry[0]][name] = id

    targets = []
    for jar, items in jars.items():
        constants = {bytes((len(name) // 256, len(name) % 256)) + name.encode(): id
                     for name, id in items.items()}
        for name in jar.namelist():
            if not name.endswith('.class') or re.search(r'datagen|/client/|mixin', name, re.I):
                continue
            data = jar.read(name)
            if any(key in data for key in constants):
                targets.append((jar.filename, name[:-6].replace('/', '.'), items))

    def extract(target):
        jar, name, items = target
        try:
            stdout = subprocess.run([str(javap), '-v', '-p', '-classpath', str(jar), name],
                                    check=True, capture_output=True, text=True, encoding='utf-8',
                                    errors='replace', timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
        main, _, bootstrap = stdout.partition('\nBootstrapMethods:')
        if not bootstrap:
            return {}
        owner = name.replace('.', '/')
        factories = {}
        for m in re.finditer(r'^  (\d+): [^\n]+\n((?:    [^\n]*\n)+)', bootstrap, re.M):
            supplier = re.search(r'REF_invokeStatic ' + re.escape(owner) + r'\.([\w$]+):\(', m[2])
            if supplier:
                factories[m[1]] = supplier[1]
        methods = {}
        for m in re.finditer(r'^  (?:private|protected|public|static) [^\n]*? ([\w$]+)\(([^\n]*?)\);\n(.*?)(?=\n  \S|\n})',
                             main, re.M | re.S):
            if not m[2] or m[2] == 'net.minecraft.world.item.Item$Properties':
                methods[m[1]] = m[3]
        values = {}
        for m in re.finditer(r'// String ([a-z0-9_]+)\n((?:\s*\d+: [^\n]*\n){1,6})', main):
            item = items.get(m[1])
            if not item or not re.search(r'Method [\w/$]+\.(?:register|registerItem|item|registerToolOrWeapon):', m[2]):
                continue
            supplier = re.search(r'// InvokeDynamic #(\d+):(?:get|apply):', m[2])
            if not supplier:
                continue
            body = methods.get(factories.get(supplier[1]), '')
            if body.count('.durability:(I)') != 1:
                continue
            instructions = [line for line in body.splitlines() if re.match(r'^\s*\d+: ', line)]
            for index, line in enumerate(instructions):
                if '.durability:(I)' not in line or index < 1:
                    continue
                value = jvm_number(instructions[index - 1])
                if value is None and '.getDurability:(I)I' in instructions[index - 1] and index >= 3:
                    slot = re.search(r'ArmorItem\$Type\.([A-Z]+):', instructions[index - 3])
                    factor = jvm_number(instructions[index - 2])
                    if slot and factor and slot[1] in ARMOR_DURABILITY:
                        value = ARMOR_DURABILITY[slot[1]] * factor
                if isinstance(value, (int, float)) and 0 < value < 2147483647:
                    values[item] = int(value)
        return values

    verified = defaultdict(set)
    with ThreadPoolExecutor(max_workers=4) as thread:
        for records in thread.map(extract, targets):
            for item, durability in records.items():
                verified[item].add(durability)
    for item, values in verified.items():
        if len(values) == 1:
            tooltips[item].setdefault('stats', []).append(f'Base durability: {next(iter(values))}')
