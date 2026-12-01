"""Build the wiki item atlas and quest index from an installed Raven profile."""
import argparse
import csv
from contextlib import ExitStack
from graphlib import TopologicalSorter
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SPRITE_SIZE = 32
COLUMNS = 32
SAMPLE_ITEMS = {
    'simplyswords:dawnquiver': ('Weapons', 'Unique claymore', [
        ('Seraph’s Draw', 'A summoned bow targets the farthest visible enemy. Its hit has a 35% chance to give Dawn Chorus, up to three stacks.'),
        ('Release timing', 'Hold use to draw. Spend one Chorus for a follow-up arrow, two for a shot that can pierce four targets, or three for converging bows.'),
    ]),
    'irons_spellbooks:iron_spell_book': ('Magic', 'Spellbook', [('Use', 'Use the Inscription Table to add eligible spells to the book. Hold it when opening the spell wheel.')]),
    'irons_spellbooks:scroll': ('Magic', 'Spell scroll', [('Use', 'Cast the specific scroll directly or inscribe an eligible spell into a book. Its school and level depend on the stack.')]),
    'minecraft:iron_sword': ('Weapons', 'Iron sword', []),
    'minecraft:shield': ('Armor', 'Off-hand defense', [('Block', 'Hold use and face the incoming attack. Leave your off hand free for the shield.')]),
    'minecraft:iron_chestplate': ('Armor', 'Chest armor', [('Defense', 'Wear it in the chest armor slot.')]),
    'minecraft:iron_pickaxe': ('Tools', 'Mining tool', [('Use', 'Carry a repairable pickaxe and check the block’s harvest requirement before mining it.')]),
    'minecraft:spyglass': ('Tools', 'Scouting tool', [('Use', 'Scan distant structures before approaching. Use chapter clues and tracking items to confirm the target.')]),
    'celestial_artifacts:fang_necklace': ('Curios', 'Necklace', [('When equipped', 'Grants attack speed. Read the equipped tooltip for the exact value in your build.')]),
    'celestial_artifacts:sands_talisman': ('Curios', 'Charm', [('When equipped', 'The damage bonus depends on the biome you are standing in.')]),
    'raven_core:potion_of_healing': ('Supplies', 'Recovery', [('Recipe', 'Shapeless crafting with a Raven Potion of Mana and a Glistering Melon Slice.'), ('Use', 'Restores a portion of your health in one quick gulp.')]),
    'raven_core:greater_potion_of_healing': ('Supplies', 'Recovery', [('Recipe', 'Check this higher grade in JEI. It uses its own conversion recipe.')]),
    'raven_core:superior_potion_of_healing': ('Supplies', 'Recovery', [('Recipe', 'Check this higher grade in JEI. It uses its own conversion recipe.')]),
}
for name, ingredients in {
    'cinderstone': 'Blaze Powder and Tuff', 'rimeglass': 'Prismarine Crystals and a Snow Block',
    'stormwire': 'a Lightning Rod and a Feather', 'hourglass': 'a Clock and an Ender Pearl',
}.items():
    SAMPLE_ITEMS[f'raven_ascendancy:{name}_pendant'] = ('Curios', 'Pendant', [('Recipe', f'Shapeless crafting with a Chain, an Amethyst Shard, {ingredients}.')])

CATEGORY = {
    'Armor': r'(^|_)(helmet|chestplate|leggings|boots|hood|robe|robes|cuirass|shield|hat|cape|greaves|armor)(_|$)',
    'Tools': r'(^|_)(pickaxe|axe|shovel|hoe|shears|fishing_rod|hammer|trowel|sickle|wrench|chisel|compass|spyglass)(_|$)',
    'Curios': r'(^|_)(ring|amulet|pendant|necklace|bracelet|belt|relic|charm|talisman|trinket|brooch|earring)(_|$)',
    'Magic': r'(^|_)(wand|spellbook|staff|scroll|spell_book|tome)(_|$)',
    'Weapons': r'(^|_)(sword|katana|dagger|spear|bow|crossbow|claymore|greatsword|rapier|mace|halberd|glaive|cutlass|scythe|gauntlet|trident)(_|$)',
}
RESOURCE = re.compile(r'^assets/([a-z0-9_]+)/(?:(models)/(item/.+|block/.+)\.json|(textures)/(.+)\.png|lang/(en_us|ru_ru)\.json)$')
QUOTED = r'"((?:\\.|[^"\\])*)"'
COLOR = re.compile(r'[§&][0-9a-fklmnor]', re.I)


def clean(text):
    text = text.replace('\\n', ' ').replace('\\"', '"').replace('\\\\', '\\').replace('\\&', '&')
    return ' '.join(COLOR.sub('', text).split()).strip()


def display(key):
    return key.split(':')[-1].replace('/', ' ').replace('_', ' ').title()


def translated(lang, prefix, key):
    return lang.get(f'{prefix}.{key.replace(":", ".").replace("/", ".")}', display(key))


def read_assets(archives):
    models, textures, langs = {}, {}, {'en_us': {}, 'ru_ru': {}}
    for jar in archives:
        for path in jar.namelist():
            match = RESOURCE.fullmatch(path)
            if not match:
                continue
            ns, model, item, texture, raw, locale = match.groups()
            if model:
                models[f'{ns}:{item}'] = (jar, path)
            elif texture:
                textures[f'{ns}:{raw}'] = (jar, path)
            else:
                try:
                    data = json.loads(jar.read(path).decode('utf-8-sig', errors='replace'), strict=False)
                except ValueError:
                    continue
                if isinstance(data, dict):
                    langs[locale].update({k: clean(v) for k, v in data.items() if isinstance(v, str)})
    return models, textures, langs


def model_layers(models, model, seen):
    if model in seen or model not in models:
        return {}
    jar, path = models[model]
    try:
        entry = json.loads(jar.read(path).decode('utf-8-sig'), strict=False)
        parent = entry.get('parent', '')
        if ':' not in parent:
            parent = 'minecraft:' + parent
        return model_layers(models, parent, seen | {model}) | entry.get('textures', {})
    except (ValueError, TypeError, AttributeError):
        return {}


def item_icon(models, textures, item, *, block_fallback=False):
    ns, name = item.split(':')
    model = f'{ns}:item/{name}'
    layers = model_layers(models, model, set())
    texture_names = [layers[k] for k in sorted(layers) if re.fullmatch(r'layer\d+', k)]
    if not texture_names:
        texture_names = [model]
        if block_fallback:
            layers = model_layers(models, f'{ns}:block/{name}', set()) | layers
            for key in ('front', 'north', 'side', 'all', 'top', 'texture', 'pane', 'particle'):
                if key in layers:
                    texture_names = [layers[key]]
                    break
            else:
                texture_names = [f'{ns}:block/{name}', model]
    sprite = Image.new('RGBA', (SPRITE_SIZE, SPRITE_SIZE))
    drawn = False
    for name in texture_names:
        for _ in range(8):
            if not name.startswith('#'):
                break
            name = layers.get(name[1:], '')
        record = textures.get(name if ':' in name else f'{ns}:{name}')
        if not record:
            continue
        jar, path = record
        try:
            with Image.open(BytesIO(jar.read(path))) as raw:
                image = raw.convert('RGBA')
            if image.height > image.width and image.height % image.width == 0 and path + '.mcmeta' in jar.NameToInfo:
                image = image.crop((0, 0, image.width, image.width))
            image.thumbnail((SPRITE_SIZE, SPRITE_SIZE), Image.Resampling.NEAREST)
            if max(image.size) <= SPRITE_SIZE // 2:
                image = image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)
            sprite.alpha_composite(image, ((SPRITE_SIZE-image.width)//2, (SPRITE_SIZE-image.height)//2))
            drawn = True
        except OSError:
            continue
    return sprite if drawn else None


def base_recipe_sections(archives, en):
    recipes = {}
    accepted = {"minecraft:crafting_shaped", "minecraft:crafting_shapeless"}
    for jar in archives:
        for path in jar.namelist():
            if not re.fullmatch(r"data/[a-z0-9_]+/recipes?/.+\.json", path):
                continue
            try:
                value = json.loads(jar.read(path).decode('utf-8-sig'), strict=False)
                if value.get('type') not in accepted:
                    continue
                result = value.get('result', {})
                item = result if isinstance(result, str) else result.get('id', result.get('item'))
                if not item or item in recipes:
                    continue
                if 'key' in value:
                    ingredients = [value['key'][key] for pattern in value['pattern'] for key in pattern if key != ' ']
                else:
                    ingredients = value['ingredients']
                counts = {}
                for ingredient in ingredients:
                    choices = ingredient if isinstance(ingredient, list) else [ingredient]
                    names = []
                    for entry in choices:
                        if isinstance(entry, dict):
                            entry = entry.get('item', '#' + entry.get('tag', ''))
                        if entry.startswith('#'):
                            names.append('any ' + display(entry[1:]).lower())
                        else:
                            names.append(translated(en, 'item', entry))
                    label = ' / '.join(dict.fromkeys(names))
                    counts[label] = counts.get(label, 0) + 1
                if counts:
                    recipes[item] = ', '.join((f'{n}× ' if n != 1 else '') + label for label, n in counts.items()) + '.'
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return recipes


def build_items(models, textures, langs, recipes):
    with (ROOT/'reference/weapon-skills.csv').open(encoding='utf-8-sig', newline='') as stream:
        skills = {row['Item ID']: row['Skill'] for row in csv.DictReader(stream)}
    en, ru = langs['en_us'], langs['ru_ru']
    rows, sprites, sprite_ids = [], [], {}
    names = {key[5:].replace('.', ':', 1): value for key, value in en.items()
             if re.fullmatch(r'item\.[a-z0-9_]+\.[a-z0-9_]+', key) and value}
    for item in sorted(set(names) | set(skills) | set(SAMPLE_ITEMS)):
        ns, key = item.split(':')
        category = SAMPLE_ITEMS.get(item, ('', '', []))[0]
        if not category and ns in ('relics_rpgs', 'more_relics'):
            category = 'Curios'
        if not category:
            category = 'Weapons' if item in skills else next((kind for kind, pattern in CATEGORY.items()
                                                              if re.search(pattern, key)), '')
        if not category:
            continue
        sprite = item_icon(models, textures, item)
        if sprite is None and item not in SAMPLE_ITEMS and item not in skills:
            continue
        icon = -1
        if sprite is not None:
            art = sprite.tobytes()
            if art not in sprite_ids:
                sprite_ids[art] = len(sprites)
                sprites.append(sprite)
            icon = sprite_ids[art]
        sections = list(SAMPLE_ITEMS.get(item, ('', '', []))[2])
        if item in skills:
            sections.append(('Weapon skill', skills[item]))
        if item in recipes and not any(label == 'Recipe' for label, _ in sections):
            sections.append(('Base recipe', recipes[item]))
        rows.append(dict(id=item, name=names.get(item, display(item)), ru=translated(ru, 'item', item),
                         category=category, kind=SAMPLE_ITEMS.get(item, ('', '', []))[1], icon=icon, sections=sections))
    atlas = Image.new('RGBA', (COLUMNS * SPRITE_SIZE, ((len(sprites)+COLUMNS-1)//COLUMNS) * SPRITE_SIZE))
    for num, sprite in enumerate(sprites):
        atlas.paste(sprite, ((num % COLUMNS) * SPRITE_SIZE, (num // COLUMNS) * SPRITE_SIZE))
    atlas.save(ROOT/'assets/item-sprites.png', optimize=True)
    rows.sort(key=lambda row: (row['id'] not in SAMPLE_ITEMS, row['name'].casefold(), row['id']))
    write_data('item-data.js', 'ravenItems', rows)
    print(f'{len(rows)} catalogue entries, {len(sprites)} unique item textures')


def named_lines(data, kind):
    return {key: clean(value) for key, value in re.findall(rf'^\s*{kind}\.([0-9A-F]{{16}})\.title: {QUOTED}', data, re.M)}


def field(body, name):
    found = re.search(rf'\b{name}: {QUOTED}', body)
    return found[1] if found else ''


def task_text(task, en):
    kind = field(task, 'type')
    if kind == 'item':
        item = next((v for v in re.findall(r'\b(?:item|id): "([\w:./]+)"', task) if ':' in v), '')
        count = re.search(r'\bcount: (\d+)', task)
        return ('Obtain', translated(en, 'item', item) + (f' ×{count[1]}' if count and count[1] != '1' else '')) if item else ('Obtain', 'The item shown in FTB Quests')
    field_by_kind = {
        'kill': ('Defeat', 'entity'), 'entity_type': ('Encounter', 'entity'),
        'structure': ('Find', 'structure'), 'dimension': ('Enter', 'dimension'),
        'observation': ('Observe', 'to_observe'), 'advancement': ('Earn advancement', 'advancement'),
    }
    if kind in field_by_kind:
        label, key = field_by_kind[kind]
        value = field(task, key)
        if kind in ('kill','entity_type','observation') and value:
            value = translated(en, 'entity', value)
        elif value:
            value = display(value)
        return label, value or 'See the quest’s objective in game'
    if kind == 'checkmark':
        return 'Complete', 'Read and confirm the quest in FTB Quests'
    return '', ''


def task_compounds(text):
    depth = 0
    quoted = False
    escaped = False
    for index, character in enumerate(text):
        if quoted:
            if escaped:
                escaped = False
            elif character == '\\':
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character == '{':
            if depth == 0:
                start = index + 1
            depth += 1
        elif character == '}':
            depth -= 1
            if depth == 0:
                yield text[start:index]


def build_quests(quests, en):
    english = (quests/'lang/en_us.snbt').read_text(encoding='utf-8-sig')
    russian = (quests/'lang/ru_ru.snbt').read_text(encoding='utf-8-sig')
    titles = named_lines(english, 'quest')
    ru_titles = named_lines(russian, 'quest')
    chapters = named_lines(english, 'chapter')
    all_chapters = []
    files = sorted((quests/'chapters').glob('*.snbt'), key=lambda p: (0 if p.name=='forgotten_realms.snbt' else 1 if p.name.startswith('chapter_') else 2, p.name))
    for path in files:
        body = path.read_text(encoding='utf-8-sig')
        chapter_id = re.search(r'^\tid: "([0-9A-F]+)"', body, re.M)[1]
        raw = body.split('\n\tquests: [', 1)[1].split('\n\t]', 1)[0]
        rows = {}
        for block in re.findall(r'^\t\t\{\n(.*?)^\t\t\}', raw, re.M | re.S):
            qid = re.search(r'^\t\t\tid: "([0-9A-F]+)"', block, re.M)[1]
            deps = re.search(r'^\t\t\tdependencies: \[(.*?)\]', block, re.M | re.S)
            requires = re.findall(r'"([0-9A-F]{16})"', deps[1]) if deps else []
            task_block = re.search(r'^\t\t\ttasks: (.*?)(?=^\t\t\t\w+:|\Z)', block, re.M | re.S)
            compounds = list(task_compounds(task_block[1])) if task_block else []
            tasks = [task_text(task, en) for task in compounds]
            task_ids = [field(task, 'id') for task in compounds if re.fullmatch(r'[0-9A-F]{16}', field(task, 'id'))]
            objective = [list(pair) for pair in dict.fromkeys(tasks) if pair[0]]
            fallback = next((pair[1] for pair in objective if pair[1] not in ('See the quest’s objective in game','Read and confirm the quest in FTB Quests')), 'Quest notes')
            title = titles.get(qid, fallback)
            rows[qid] = dict(id=qid, name=title, ru=ru_titles.get(qid, ''), requires=requires, objectives=objective, taskIds=task_ids)
        sort = TopologicalSorter({key: [dep for dep in row['requires'] if dep in rows] for key, row in rows.items()})
        chapter_name = chapters.get(chapter_id, display(path.stem))
        if chapter_name.startswith('{'):
            chapter_name = display(path.stem)
        all_chapters.append(dict(id=path.stem, name=chapter_name, quests=[rows[key] for key in sort.static_order()]))
    write_data('quest-data.js', 'ravenQuests', all_chapters)
    print(f'{sum(len(c["quests"]) for c in all_chapters)} quest records in {len(all_chapters)} chapters')


def write_data(name, key, value):
    text = 'window.'+key+' = '+json.dumps(value, ensure_ascii=False, separators=(',',':'))+';\n'
    (ROOT/'reference'/name).write_text(text, encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', type=Path, help='Installed Prism instance Minecraft directory')
    parser.add_argument('vanilla', type=Path, help='Minecraft 1.21.1 client JAR containing assets')
    args = parser.parse_args()
    archives = [args.vanilla, *sorted((args.game/'mods').glob('*.jar'))]
    with ExitStack() as stack:
        jars = [stack.enter_context(ZipFile(p)) for p in archives]
        models, textures, langs = read_assets(jars)
        build_items(models, textures, langs, base_recipe_sections(jars, langs['en_us']))
        build_quests(args.game/'config/ftbquests/quests', langs['en_us'])


if __name__ == '__main__':
    main()
