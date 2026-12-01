"""Turn an isolated Minecraft runtime capture into the wiki tooltip and recipe data."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image
from item_use_details import equipment_facts
from item_exact_details import add_exact_details, registered_durabilities
from item_review_details import add_review_details
from read_pack_reference import extract_recipes, configured_tooltips, read_data, pack_order
from build_wiki_data import ROOT, COLUMNS, SPRITE_SIZE, COLOR, display, item_icon, read_assets, translated, write_data, SAMPLE_ITEMS


STATIONS = {
    'minecraft:crafting_shaped': 'Crafting Table · Shaped',
    'minecraft:crafting_shapeless': 'Crafting Table · Shapeless',
    'minecraft:smelting': 'Furnace', 'minecraft:blasting': 'Blast Furnace',
    'minecraft:smoking': 'Smoker', 'minecraft:campfire_cooking': 'Campfire',
    'minecraft:stonecutting': 'Stonecutter', 'minecraft:smithing_transform': 'Smithing Table',
    'minecraft:smithing_trim': 'Smithing Table · Armor trim',
}
REQUIREMENT = re.compile(r'\brequires?\b|\brequirements?\b|\baptitude\b|\bminimum (?:\w+ )?level\b', re.I)
STATS = re.compile(r'^\s*[+-]?\d|\b(?:attack (?:damage|speed|range)|armor toughness|knockback resistance|durability|max mana|spell power|mining speed|critical chance)\b', re.I)
HIDDEN = re.compile(r'^\s*(?:press|hold)\s+.*(?:details|tooltip|display|effects|shift|ctrl|control|alt)|ravenwikicapture', re.I)
COMMON_FIELDS = ('template','base','addition','ingredient','ingredients','input','inputs','catalyst')


def lines(values):
    return list(dict.fromkeys(text for item in values if isinstance(item, str)
                              if (text := COLOR.sub('', item).replace('\uFFFD', '').strip()) and not HIDDEN.search(text)))


def jsonl(path):
    with path.open(encoding='utf-8-sig') as source:
        return [json.loads(row) for row in source if row.strip()]


def ingredients(value):
    if isinstance(value, str) and ':' in value and not value.startswith('#'):
        return [value]
    if isinstance(value, list):
        return [item for candidate in value for item in ingredients(candidate)]
    if isinstance(value, dict):
        return [item for key in ('item', 'id', 'items') for item in ingredients(value.get(key))]
    return []


def result_items(value):
    if not isinstance(value, dict):
        return []
    return list(dict.fromkeys(item for key in ('result','results','output','outputs') for item in ingredients(value.get(key))))


def collect_recipes(rows):
    station_names, station_indexes = [], {}
    choices, choice_indexes = [[]], {(): 0}
    recipes, used = [], set()
    for row in rows:
        recipe_type = row['type']
        pretty = STATIONS.get(recipe_type) or ('Crafting Table · Special' if recipe_type.startswith('minecraft:crafting_special_') else display(recipe_type))
        if pretty not in station_indexes:
            station_indexes[pretty] = len(station_names)
            station_names.append(pretty)
        body = row.get('data', {})
        body = body if isinstance(body, dict) else {}
        input_slots = row.get('slots', [])
        pattern = body.get('pattern')
        width = height = 0
        extra = list(row.get('notes', []))
        if isinstance(pattern, list) and pattern and all(isinstance(line,str) for line in pattern):
            width, height = max(map(len,pattern)),len(pattern)
            if width > 3 or height > 3:
                width = height = 0
            elif len(input_slots) != width*height:
                listed = iter([slot for slot in input_slots if slot])
                input_slots = [next(listed, ingredients(body.get('key', {}).get(char))) if char!=' ' else []
                               for line in pattern for char in line.ljust(width)]
        if not input_slots and 'outputs' not in row:
            input_slots = [
                found
                for field in COMMON_FIELDS
                for candidate in (body[field] if field in ('ingredients', 'inputs') and isinstance(body.get(field), list)
                                  else [body.get(field)])
                if (found := ingredients(candidate))
            ]
        slot_keys = []
        for options in input_slots:
            key=tuple(dict.fromkeys(options))
            if key not in choice_indexes:
                choice_indexes[key]=len(choices)
                choices.append(list(key))
            slot_keys.append(choice_indexes[key])
            used.update(key)
        outputs = row.get('outputs')
        if outputs is None:
            outputs = [(id, row.get('count', 1)) for id in ([row['result']] if row.get('result') else result_items(body))]
        if not outputs:
            extra.append('The registered recipe has a context-dependent result. Open its station or JEI for the exact result.')
        if not any(slot_keys):
            extra.append('This recipe does not expose a fixed ingredient list to Minecraft’s recipe manager.')
        cook=body.get('cookingtime')
        if isinstance(cook,(int,float)):
            extra.append(f'Cook time {cook / 20:g} seconds.')
        if isinstance(body.get('experience'),(int,float)) and body['experience']:
            extra.append(f'{body["experience"]:g} experience.')
        quantities = row.get('quantities', [])
        for outcome, count in outputs or [('', 1)]:
            if outcome:
                used.add(outcome)
            recipes.append([row['id'],outcome,count,station_indexes[pretty],width,height,slot_keys,' '.join(extra),quantities if any(n != 1 for n in quantities) else []])
    return {'recipes': recipes, 'choices': choices, 'stations': station_names}, used


def collect_tooltips(rows, recipe_outputs):
    tooltips = {}
    for row in rows:
        base, expanded = row.get('base',{}),row.get('expanded',{})
        if 'native' not in base and 'native' not in expanded:
            continue
        normal = lines(base.get('native',[])[1:])
        shift = lines(expanded.get('native',[])[1:])
        ability = lines(base.get('ability',[]) + expanded.get('ability',[]))
        ability = [line for line in ability if line not in ('§SECTION§','SECTION_MARKER','AFFIX_DIVIDER') and any(c.isalpha() for c in line)]
        requirements = [text for text in dict.fromkeys(normal + shift) if REQUIREMENT.search(text)]
        stats = [text for text in dict.fromkeys(normal + shift) if STATS.search(text) and text not in requirements]
        native = [text for text in normal if text not in requirements and text not in stats and text not in ability]
        extra = [text for text in shift if text not in normal and text not in requirements and text not in stats and text not in ability]
        tooltips[row['id']] = {
            key: value for key, value in {'badges': lines(base.get('badges',[])), 'stats':stats,
                'requirements':requirements,'effects':ability,'native':native,'expanded':extra,
                'recipes':recipe_outputs.get(row['id'],0)}.items() if value
        }
    return tooltips


def build_recipe_atlas(ids, catalogue, assets):
    models, textures, langs = assets
    en = langs['en_us']
    atlas_path = ROOT/'assets/item-sprites.png'
    with Image.open(atlas_path) as source:
        previous = source.convert('RGBA')
    index = max(row['icon'] for row in catalogue.values()) + 1
    extra = []
    seen_sprites = {}
    article_items = {}
    for item in sorted(ids):
        cat = catalogue.get(item)
        if cat:
            name, icon = cat['name'], cat['icon']
        else:
            name, icon = translated(en, 'item', item), -1
            if name == display(item):
                name = translated(en, 'block', item)
        if icon < 0:
            sprite = item_icon(models, textures, item, block_fallback=True)
            if sprite is not None:
                pixels = sprite.tobytes()
                if pixels not in seen_sprites:
                    seen_sprites[pixels] = index + len(extra)
                    extra.append(sprite)
                icon = seen_sprites[pixels]
        article_items[item] = [name, icon, bool(cat)]
    columns = 64
    rows = (index + len(extra) + columns - 1) // columns
    target = Image.new('RGBA', (columns * SPRITE_SIZE, rows * SPRITE_SIZE))
    for n in range(index):
        x, y = (n % COLUMNS) * SPRITE_SIZE, (n // COLUMNS) * SPRITE_SIZE
        sprite = previous.crop((x, y, x + SPRITE_SIZE, y + SPRITE_SIZE))
        target.paste(sprite, ((n % columns) * SPRITE_SIZE, (n // columns) * SPRITE_SIZE))
    for n, sprite in enumerate(extra, index):
        target.paste(sprite, ((n % columns) * SPRITE_SIZE, (n // columns) * SPRITE_SIZE))
    target.save(ROOT / 'assets/recipe-sprites.png', optimize=True)
    return article_items


def add_relic_catalogue_items(catalogue, assets):
    models, textures, langs = assets
    en, ru = langs['en_us'], langs['ru_ru']
    additions = []
    for key, name in en.items():
        match = re.fullmatch(r'item\.(relics_rpgs|more_relics)\.([a-z0-9_]+)', key)
        if not match:
            continue
        id = ':'.join(match.groups())
        if id in catalogue:
            continue
        sprite = item_icon(models, textures, id)
        if sprite is not None:
            additions.append((id, name, sprite))
    if not additions:
        return
    atlas_path = ROOT / 'assets/item-sprites.png'
    first = max(record['icon'] for record in catalogue.values()) + 1
    height = ((first + len(additions) + COLUMNS - 1) // COLUMNS) * SPRITE_SIZE
    atlas = Image.new('RGBA', (COLUMNS * SPRITE_SIZE, height))
    with Image.open(atlas_path) as previous:
        atlas.paste(previous, (0, 0))
    for n, (id, name, sprite) in enumerate(additions, first):
        atlas.paste(sprite, ((n % COLUMNS) * SPRITE_SIZE, (n // COLUMNS) * SPRITE_SIZE))
        catalogue[id] = dict(id=id, name=name, ru=translated(ru, 'item', id), category='Curios',
                             kind='Relic', icon=n, sections=[])
    atlas.save(atlas_path, optimize=True)
    rows = sorted(catalogue.values(), key=lambda row: (row['id'] not in SAMPLE_ITEMS, row['name'].casefold(), row['id']))
    write_data('item-data.js', 'ravenItems', rows)
    print(f'Added {len(additions)} relics to the catalog.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--capture', type=Path)
    mode.add_argument('--tooltips-only', action='store_true')
    parser.add_argument('--server-celestial', type=Path)
    parser.add_argument('--server-equipment-config', type=Path)
    parser.add_argument('--javap', type=Path)
    parser.add_argument('game',type=Path)
    parser.add_argument('vanilla',type=Path)
    args=parser.parse_args()
    catalog_text=(ROOT/'reference/item-data.js').read_text(encoding='utf-8-sig')
    catalogue={row['id']:row for row in json.loads(catalog_text.split(' = ',1)[1].strip().rstrip(';'))}
    if args.tooltips_only:
        dataset = json.loads((ROOT/'reference/crafting-data.json').read_text(encoding='utf-8'))
    elif args.capture:
        recipe_rows = jsonl(args.capture/'recipes.jsonl')
        tooltip_rows = jsonl(args.capture/'tooltips.jsonl')
        expected = int((args.capture/'recipe-count.txt').read_text())
        if len(recipe_rows) != expected or {row['id'] for row in tooltip_rows} != set(catalogue):
            raise ValueError('The runtime export is incomplete.')
    else:
        recipe_rows = list(extract_recipes(args.game, args.vanilla))
    if not args.tooltips_only:
        dataset, used = collect_recipes(recipe_rows)
    count={}
    for record in dataset['recipes']:
        count[record[1]]=count.get(record[1],0)+1
    with ExitStack() as stack:
        archives=[stack.enter_context(ZipFile(p)) for p in (args.vanilla,*sorted((args.game/'mods').glob('*.jar')))]
        assets = read_assets(archives)
        if not args.capture:
            add_relic_catalogue_items(catalogue, assets)
        if not args.tooltips_only:
            dataset['items'] = build_recipe_atlas(used | set(catalogue), catalogue, assets)
        if args.capture:
            tooltips=collect_tooltips(tooltip_rows,count)
        else:
            _, tags, mods = read_data(args.game, args.vanilla)
            tooltips = configured_tooltips(args.game, catalogue, assets[2]['en_us'], count, archives, tags, mods,
                                           server_celestial=args.server_celestial)
            sparse, filled = equipment_facts(catalogue, tooltips, archives, list(pack_order(args.game)), tags, dataset,
                                             assets[2]['en_us'], args.javap)
            add_exact_details(tooltips, catalogue, assets[2]['en_us'], args.server_equipment_config)
            registered_durabilities(args.javap, assets[0], catalogue, tooltips)
            print(f'Added source-backed item details to {len(filled)} of {len(sparse)} sparse cards.')
            if sparse - filled:
                print('Remaining:', ' '.join(sorted(sparse - filled)))
        add_review_details(tooltips, catalogue)
    write_data('tooltip-data.js','ravenTooltips',tooltips)
    if not args.tooltips_only:
        dataset['recipeCount'] = len(recipe_rows)
        (ROOT/'reference/crafting-data.json').write_text(json.dumps(dataset,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')
    fields = ('stats', 'effects', 'requirements', 'setBonuses')
    print(sum(any(t.get(key) for key in fields) for t in tooltips.values()), 'catalog items with tooltip details.')


if __name__=='__main__':
    main()
