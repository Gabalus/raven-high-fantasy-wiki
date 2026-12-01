"""Verified details for sparse cards, from Production JARs and recipe data."""


def add_review_details(tooltips, catalogue):
    def add(item_id, *, stats=(), effects=(), requirements=(), component=False, native=()):
        if item_id not in catalogue:
            return
        card = tooltips.setdefault(item_id, {})
        for field, lines in (('stats', stats), ('effects', effects), ('requirements', requirements), ('native', native)):
            if lines:
                card[field] = list(dict.fromkeys([*card.get(field, []), *lines]))
        if component:
            card['craftingComponent'] = True

    def equipment(item_id, uses, damage=None, speed=None, mining=None, **details):
        stats = [f'Base durability: {uses}']
        if damage is not None:
            stats.append(f'Base attack damage: {damage:g}')
        if speed is not None:
            stats.append(f'Base attack speed: {speed:g}')
        if mining is not None:
            stats.append(f'Material mining speed: {mining:g}')
        add(item_id, stats=stats, **details)

    # Confirmed recipe parts or plain ingredient items in the installed registries.
    for material in ('aeternium', 'terminite', 'thallasium'):
        for part in ('axe_head', 'hammer_head', 'hoe_head', 'pickaxe_head', 'shovel_head', 'sword_blade', 'sword_handle'):
            add(f'betterend:{material}_{part}', component=True)
    for part in ('core', 'crystal', 'pommel', 'shaft'):
        add(f'artificers_almanac:staff_{part}', component=True)
    for item_id in (
        'alshanex_familiars:rusty_helmet', 'apothic_enchanting:inert_trident', 'archaion:echo_mace_upgrade_smithing_template',
        'armory_rpgs:epic_armor_upgrade', 'clockwork:crossbow_barrel',
        'legendary_monsters:knights_sword_blade_half', 'legendary_monsters:somber_key_ring',
        'pastel:fanciful_belt', 'pastel:fanciful_bismuth_ring', 'pastel:fanciful_pendant',
        'pastel:fanciful_tuff_ring', 'valoria:relic_gold', 'vynxs_expansion:nyrex_armor_fragment',
        'vynxs_expansion:spear_fragment', 'vynxs_expansion:staff_core', 'witchery:gold_ring',
    ):
        add(item_id, component=True)
    add('armory_rpgs:epic_armor_upgrade', effects=(
        'Combines specialized armor with its upgrade crystal at a Smithing Table.',))
    for item_id in ('supplementaries:blast_armor_trim_smithing_template',
                    'yungscavebiomes:ancient_armor_trim_smithing_template'):
        add(item_id, component=True, effects=('Applies a cosmetic pattern at a Smithing Table with a trim material.',))

    # Vanilla Backport 1.2.2. Spear damage uses the tier bonus plus the player's one base damage.
    for tool, damage, speed in (('sword', 5, 1.6), ('axe', 9, 0.8), ('hoe', 1, 2),
                                ('pickaxe', 3, 1.2), ('shovel', 3.5, 1)):
        equipment(f'minecraft:copper_{tool}', 190, damage, speed, 5 if tool != 'sword' else None)
    for material, uses, damage, cycle in (
        ('wooden', 59, 1, 0.65), ('stone', 131, 2, 0.75), ('copper', 190, 2, 0.85),
        ('iron', 250, 3, 0.95), ('golden', 32, 1, 0.95), ('diamond', 1561, 4, 1.05),
        ('netherite', 2031, 5, 1.15),
    ):
        equipment(f'minecraft:{material}_spear', uses, damage, round(1 / cycle, 2), effects=(
            'Jab with the attack button or hold use to charge. Charge damage scales with relative movement speed.',))
    equipment('kobolds:kobold_iron_spear', 1028, 4, 1.18, effects=(
        'With Vanilla Backport, jab with the attack button or hold use to charge.',))
    for material, armor in (('copper', 4), ('iron', 5), ('golden', 7), ('diamond', 11), ('netherite', 19)):
        add(f'minecraft:{material}_nautilus_armor', stats=(f'Armor for the nautilus: {armor}',),
            requirements=('Fits a nautilus’s armor slot.',))
        if material in ('copper', 'netherite'):
            add(f'minecraft:{material}_horse_armor', stats=(f'Armor for the horse: {armor}',),
                requirements=('Fits a horse’s armor slot.',))
    for material, armor, toughness in (('iron', 6, 0), ('gold', 5, 0), ('diamond', 8, 2), ('netherite', 8, 3)):
        stats = [f'Armor for the dragonfly: {armor}']
        if toughness:
            stats.append(f'Armor toughness for the dragonfly: {toughness}')
        add(f'crittersandcompanions:{material}_dragonfly_armor', stats=stats,
            requirements=('Fits a dragonfly’s body armor slot.',))
    for material, armor in (('iron', 10), ('gold', 20), ('diamond', 30), ('netherite', 35)):
        add(f'iceandfire:{material}_hippogryph_armor', stats=(f'Armor for the hippogryph: {armor}',),
            requirements=('Fits a hippogryph’s armor slot.',))
    add('iss_magicfromtheeast:jade_pagoda_horse_armor', requirements=('Fits a horse’s armor slot.',))

    # Tool tiers and properties in their installed item registries.
    for tool, damage, speed in (('sword', 7, 1.6), ('axe', 9, 1), ('pickaxe', 5, 1.2), ('shovel', 5.5, 1)):
        effects = ['Spends mana in place of durability when the wielder has enough mana.']
        if tool == 'pickaxe':
            effects.append('Mines a 3 × 3 area. Sneak to mine one block.')
        equipment(f'artificers_almanac:manasteel_{tool}', 1200, damage, speed,
                  8.5 if tool != 'sword' else None, effects=effects)
    for material, uses, mining, damage in (
        ('bone', 59, 2, 4), ('copper', 125, 5, 5), ('iron', 250, 6, 6),
        ('gold', 32, 10, 4), ('diamond', 1561, 8, 7), ('netherite', 2032, 9, 8),
    ):
        equipment(f'butchery:{material}_hammer', uses, damage, 1.2, mining)
    for tool, damage, speed in (('sword', 6, 1.6), ('axe', 9, 0.9), ('hoe', 1, 3),
                                ('pickaxe', 4, 1.2), ('shovel', 4.5, 1)):
        equipment(f'cataclysm:black_steel_{tool}', 750, damage, speed, 8 if tool != 'sword' else None)
    for material, uses in (('iron', 250), ('gold', 32), ('diamond', 1561), ('netherite', 2031), ('runic', 2031)):
        equipment(f'simplyswords:{material}_scythe', uses)
    equipment('witchery:koboldite_pickaxe', 2031, 6, 1.2, 9)
    equipment('witchery:death_sickle', 500)
    equipment('archaion:echo_mace', 250, 8, 0.8)
    equipment('clockwork:barrel_crossbow', 465)
    for tool in ('axe', 'hoe', 'pickaxe', 'shovel'):
        add(f'celestial_artifacts:earth_{tool}', stats=(
            '+4 blocks of block interaction range', '+4 blocks of entity interaction range'))
    for item, uses, mining, effect in (
        ('tender_pickaxe', 16, 4, 'Comes with Silk Touch I.'),
        ('lucky_pickaxe', 16, 4, 'Comes with Fortune III.'),
        ('resonant_pickaxe', 16, 4, 'Comes with Resonance I, which lets qualifying blocks drop intact or retain special properties.'),
        ('dragonrending_pickaxe', 10000, 11.5, 'Comes with Razing III, which increases mining speed against harder blocks.'),
        ('oblivion_pickaxe', 1143, 20, 'Comes with Voiding I. Mining without a no-block-drops enchantment costs an additional 5,000 durability.'),
    ):
        equipment(f'pastel:{item}', uses, mining=mining, effects=(effect,))
    equipment('pastel:malachite_crossbow', 1536, effects=(
        'Comes with Piercing V. Accepts arrows and Pastel Glass Arrows.',))
    equipment('pastel:knotted_sword', 1536, effects=(
        'Block just before an impact to strengthen your counterattack.',
        'Release block in midair to lunge and poison a target hit during the lunge.',))
    for item in ('cincinnasite_hammer', 'cincinnasite_hammer_diamond', 'nether_ruby_hammer'):
        add(f'betternether:{item}', native=('Compatibility item registered only when Vanilla Hammers is installed.',))

    for item, uses in (
        ('iceandfire:dread_queen_sword', 4000), ('iceandfire:fishing_spear', 64),
        ('legendary_monsters:shattered_greatsword', 1500), ('legendary_monsters:void_sword', 1100),
    ):
        equipment(item, uses)
    equipment('legendary_monsters:sharp_battle_axe', 2450, mining=9)
    equipment('legendary_monsters:dinosaur_bone_shield', 2750, effects=('The dropped shield resists fire.',))
    equipment('cataclysm:azure_sea_shield', 514, effects=('Repair with Lacrima.',))
    equipment('iceandfire:dragonbone_bow', 584, effects=('Accepts Dragon Bone Arrows as well as ordinary arrows.',))
    equipment('iceandfire:lich_staff', 100, effects=('Fires a Dread Lich skull when used.',))
    equipment('asterismarcanum:astral_leggings', 555, requirements=('Armor slot: Legs',))
    for item, uses, slot in (
        ('oblivionmancer_hat', 407, 'Head'), ('oblivionmancer_leggings', 555, 'Legs'),
        ('stormmancer_hood', 869, 'Head'), ('stormmancer_leggings', 1185, 'Legs'),
    ):
        equipment(f'legendary_spellbooks:{item}', uses, requirements=(f'Armor slot: {slot}',))
    for piece, slot in (('hood', 'Head'), ('robes', 'Chest'), ('greaves', 'Feet')):
        add(f'magic_of_color:bedrock_warlock_{piece}',
            stats=('+150 maximum mana', '+15% Eldritch spell power', '+5% spell power'),
            effects=('Unbreakable.',), requirements=(f'Armor slot: {slot}',))
    equipment('magic_of_color:gilded_magicians_hood', 132, requirements=('Armor slot: Head',))
    add('elemental_synergies:aerospec_robes', requirements=('Armor slot: Chest',), effects=('Unbreakable.',))
    add('quark:forgotten_hat', stats=(
        '+1 luck', '+2 blocks of block interaction range', '+2 blocks of entity interaction range'),
        requirements=('Armor slot: Head',), effects=('Unbreakable.',))

    for item, stats, effects in (
        ('golden_bracelet', ('+10% mana regeneration',), ()),
        ('aechor_bracelet', ('+50 maximum mana', '+15% Nature spell power', '+10% Nature magic resistance'), ()),
        ('emerald_bracelet', ('+10% cast time reduction',), ('Refreshes Hero of the Village I while equipped.',)),
        ('mana_bracelet', ('+100 maximum mana',), ()),
    ):
        add(f'aether_chronicles:{item}', stats=stats, effects=effects, requirements=('Accessory slot: Miscellaneous',))

    for item, stats in {
        'aether_chronicles:skyroot_staff': ('+50 maximum mana', '+15% mana regeneration'),
        'aether_chronicles:gravitite_staff': ('+100 maximum mana', '+15% mana regeneration', '+15% Aether spell power'),
        'aero_additions:air_staff': ('+15% Wind spell power', '+5% spell power', '−25% gravity while held'),
        'cataclysm_spellbooks:bloom_stone_staff': ('+15% Nature spell power', '+35% mana regeneration'),
        'cataclysm_spellbooks:coral_staff': ('+15% Abyssal magic power', '+25% mana regeneration'),
        'cataclysm_spellbooks:amber_staff': ('+10% Nature spell power', '+10% Holy spell power', '+30% Specified Sand spell power', '+5% summon damage', '+30% mana regeneration'),
        'cataclysm_spellbooks:void_staff': ('+15% Ender spell power', '+15% cast time reduction', '+5% cooldown reduction'),
        'discerning_the_eldritch:staff_of_ascension': ('+10% Eldritch spell power', '+25% cast time reduction', '+15% cooldown reduction'),
        'iss_magicfromtheeast:taiji_sword': ('+2 armor while held', '+20% mana regeneration', '+10% spell power'),
        'tempest_almanac:astral_staff': ('+15% Astral spell power', '+100 maximum mana'),
        'wind_spellbooks:wind_staff': ('+25% casting movement speed', '+15% Wind spell power', '+5% spell power'),
    }.items():
        add(item, stats=stats)
    for item, uses, stats, spells in (
        ('aether_chronicles:draculas_dagger', 2031, ('+15% Blood spell power', '+100 maximum mana'), ('Blood Needles X',)),
        ('aether_chronicles:moa_hammer', 2031, ('+15% Aether spell power', '+100 maximum mana'), ('Fang Strike X',)),
        ('aero_additions:wind_sword', 1561, ('+10% Wind spell power', '+1.5 attack knockback'), ('Wind Blade X',)),
        ('discerning_the_eldritch:ritual_dagger', 900, ('+5% Eldritch spell power', '+5% Ritual magic power'), ('Sacrifice I',)),
        ('discerning_the_eldritch:forlorn_rapier', 1061, ('+5% Eldritch spell power',), ('Counterspell I',)),
        ('ess_requiem:rotten_sickle', 250, ('+5% Blood spell power',), ('Sacrifice II',)),
        ('ess_requiem:scythe_of_frozen_dreams', 2500, ('+15% Ice spell power',), ('Glacial Sculpting I', 'Lord of Frost I')),
    ):
        add(item, stats=(f'Base durability: {uses}', *stats), effects=tuple(f'Preset spell · {spell}' for spell in spells))
    add('ess_requiem:scythe_of_rotten_dreams', stats=('Base durability: 2500', '+15% Blood spell power'))
    add('discerning_the_eldritch:starmetal_scythe', stats=(
        'Base durability: 2261', '+10% Ender spell power', '+10% Ender magic resistance'))
    for item, school, spell in (
        ('elder_guardian', 'Water', 'Water Bomb'), ('ender_dragon', 'Arcane', 'Dragonclaw'),
        ('glacial', 'Frost', 'Avalanche'), ('wither', 'Soul', 'Wither Pulse'),
    ):
        add(f'berserker_rpg:{item}_berserker_axe', stats=('+10% rage modifier', f'+2 {school} spell power'),
            effects=(f'Loot & Explore integration spell · {spell}',),
            requirements=('Optional Loot & Explore variant. Availability depends on loaded integrations.',))
    add('bards_rpg:elder_guardian_harp_crossbow', effects=('Integration preset · Reef Arrows',),
        requirements=('Optional Loot & Explore variant. Availability depends on loaded integrations.',))
    add('vynxs_expansion:aberration_staff', effects=('Preset spell · Altar of Eternal Damnation X',))
    add('valoria:glaive', stats=('+1 block of entity interaction range',),
        effects=('Its active sweep applies 1.35× damage to enemies caught in the arc.',))
    add('valoria:wicked_shield', effects=('Supports Valoria’s shield parry.',))

    # Special actions in the item's own tooltip, guidebook, or use handler.
    for item, lines in {
        'aces_spell_utils:example_roar_ring': ('Use to trigger a cosmetic ring-shaped roar effect.',),
        'archaion:echo_mace': ('Throws a projectile that ricochets off terrain or mobs up to four times and gets stronger with each rebound.', 'You can use off-hand items while sneaking with the mace.'),
        'alshanex_familiars:broken_shield': ('Familiar consumable · applies blocking tier 1.',),
        'chipped:chisel': ('Use to open a portable Chipped workbench for block variants.',),
        'clockwork:barrel_crossbow': ('Hold use to cycle through loading and firing while ammunition is available.',),
        'create:belt_connector': ('Use on two compatible shafts to connect them with a mechanical belt. Sneak-use to cancel a selection.',),
        'handcrafted:hammer': ('Use on compatible furniture to change its shape or appearance.',),
        'hyper_n_hieis_shenanigans:ten_shadows_scroll': ('Burn it on the altar in Shibuya to start the Ten Shadows ritual.',),
        'irons_spellbooks:hither_thither_wand': ('Preset spell · Portal I',),
        'legendarysurvivaloverhaul:shield_container': ('Hold use for 1.5 seconds to gain Regeneration II for 10 seconds.', 'Adds 2 shield health when the health overhaul is enabled.'),
        'mowziesmobs:sculptor_staff': ('Right-click to launch three rocks in the direction you aim after a short delay.',),
        'mowziesmobs:wrought_axe': ('Unbreakable by default. The breakable axe option can change this.', 'Right-click for a wide swing. Sneak-right-click to slam the ground and create a shockwave.'),
        'immersive_portals:portal_wand': ('Create, drag, or copy a portal using the wand’s modes.',),
        'l2hostility:trait_adder_wand': ('Use on a mob to increase the selected trait by one level. Sneak-use to reduce it by one level.', 'Use while aiming away from mobs to cycle traits.'),
        'pastel:mysterious_compass': ('Points to the Forsaken Cathedral after you unlock Mysterious Locket socketing.',),
        'quark:ancient_tome': ('Upgrades a compatible enchantment by one level, up to one above its normal cap.',),
        'quark:hammer': ('Applies the selected Quark block variant to a compatible block you have already placed.',),
        'quark:trowel': ('Places a random building block from your hotbar. More slots holding the same block increase its chance of being selected.',),
        'raidsenhanced:zapper_staff': ('Fires ball lightning. Aim at the ground to call lightning around yourself instead.',),
        'regions_unexplored:iridescent_ring': ('Produces cosmetic sparkles around you while selected in the hotbar.',),
        'supplementaries:hat_stand': ('Displays headgear. The server can allow it to display other items.',),
        'waystones:bound_scroll': ('Teleports you to the Waystone stored on this scroll.',),
        'waystones:portal_scroll': ('Opens a temporary portal to a selected Waystone when there is room to place it.',),
        'waystones:return_scroll': ('Returns to your active return portal, or to the nearest available Waystone.',),
        'waystones:warp_scroll': ('Lets you choose an eligible Waystone. Consumed on successful teleport.',),
        'witchery:death_sickle': ('Use to throw the sickle. Each throw uses one durability and starts a 2-second cooldown.',),
        'yigd:death_scroll': ('When enabled, use a bound scroll to teleport to its stored death location.',),
    }.items():
        add(item, effects=lines)
    add('immersive_portals:portal_wand', requirements=(
        'Requires operator permissions or a server setting that allows use in your game mode.',))
    add('witchery:curse_sigil_scroll', effects=('Consume to learn the Curse Ward sigil.',),
        native=('Hobgoblin trade · Palevine Ink and a Drop of Luck.',))
    add('witchery:voodoo_sigil_scroll', effects=('Consume to learn the Voodoo Ward sigil.',),
        native=('Hobgoblin trade · Palevine Ink and a Voodoo Protection Poppet.',))
    for tier in (1, 2, 3):
        add(f'alshanex_familiars:armor_plate_tier_{tier}', effects=(f'Familiar consumable · applies armor tier {tier}.',))
