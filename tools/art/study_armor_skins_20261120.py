"""Bounded offline reference capture; never writes production assets."""
from pathlib import Path
import hashlib
import io
import json
import re
import zipfile
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/art/armor-skin-three-20261120'
ARCHIVE = ROOT / 'docs/art/armor-three-whole-20261112/wizardsreborn-fixed.zip'
PRIOR = ROOT / 'docs/art/armor-zanite-whole-20261114'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def check_protected():
    result = {}
    for filename in ['protected-after.json', 'priority-after.json']:
        old = json.loads((PRIOR / filename).read_text())
        actual = {p: sha((ROOT / p).read_bytes()) for p in old}
        assert actual == old, f'Protected source changed: {filename}'
        result[filename] = actual
    return result

def main():
    before = check_protected()
    OUT.mkdir(exist_ok=False)
    save('protected-before.json', before)
    for label, path in [('global', Path('/Users/a15356015027/.codex/user-preferences/texture-requirements.md')),
                        ('project', ROOT / 'docs/art/USER_TEXTURE_REQUIREMENTS.md')]:
        (OUT / f'requirements-{label}.md').write_bytes(path.read_bytes())
    cases = {
        'soul_hunter': ['hood', 'costume', 'trousers', 'boots'],
        'royal_guard': ['hat', 'costume', 'trousers', 'boots'],
        'magnificent_maid': ['headwear', 'suit', 'stockings', 'boots'],
    }
    java_names = ['SoulHunterSkin', 'RoyalGuardSkin', 'MagnificentMaidSkin', 'ArcaneArmorClassSkinEntry',
                  'SoulHunterArmorModel', 'InventorWizardArmorModel', 'MagnificentMaidArmorModel',
                  'MagnificentMaidSlimArmorModel', 'WizardsRebornItemSkins', 'WizardsRebornModels',
                  'InventorWizardArmorItem', 'ArcaneArmorItem']
    entries = []
    manifest = []
    with zipfile.ZipFile(ARCHIVE) as z:
        names = z.namelist()
        entries += [n for n in names if n.endswith('.java') and Path(n).stem in java_names]
        for case, parts in cases.items():
            for part in parts:
                for kind in ['models/item/skin', 'textures/item/skin']:
                    suffix = '.json' if kind.startswith('models') else '.png'
                    entries += [n for n in names if n.endswith(f'/assets/wizards_reborn/{kind}/{case}_{part}{suffix}')]
            entries += [n for n in names if n.endswith(f'/textures/models/armor/skin/{case}.png')]
        entries += [n for n in names if n.endswith('/textures/models/armor/skin/magnificent_maid_slim.png')]
        entries += [n for n in names if n.endswith('.json') and '/recipes/' in n
                    and any(f'/{c}_trim.json' in n for c in cases)]
        for n in sorted(set(entries)):
            relative = n.split('/', 1)[1]
            target = OUT / 'native' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            data = z.read(n)
            target.write_bytes(data)
            row = {'archive_entry': n, 'local': str(target.relative_to(ROOT)), 'sha256': sha(data), 'bytes': len(data)}
            if n.endswith('.png'):
                im = Image.open(io.BytesIO(data))
                row.update(size=list(im.size), mode=im.mode)
            manifest.append(row)
        # Only integer-nearest enlargements of author PNGs; no wearable simulation.
        sheet = Image.new('RGB', (1100, 1100), '#52585c')
        draw = ImageDraw.Draw(sheet)
        for i, (case, parts) in enumerate(cases.items()):
            y = i * 365
            draw.text((12, y + 4), f'{case} / AUTHOR REFERENCE - NOT DYNASTY OR GAME CAPTURE', fill='white')
            for j, part in enumerate(parts):
                row = next(r for r in manifest if r['archive_entry'].endswith(f'/textures/item/skin/{case}_{part}.png'))
                im = Image.open(ROOT / row['local']).convert('RGBA')
                assert im.width <= 64 and im.height <= 64
                scaled = im.resize((im.width * 5, im.height * 5), Image.Resampling.NEAREST)
                sheet.paste(scaled, (12 + j * 170, y + 30), scaled)
                draw.text((12 + j * 170, y + 195), part, fill='white')
            atlas = next(r for r in manifest if r['archive_entry'].endswith(f'/armor/skin/{case}.png'))
            im = Image.open(ROOT / atlas['local']).convert('RGBA')
            scaled = im.resize((im.width * 3, im.height * 3), Image.Resampling.NEAREST)
            sheet.paste(scaled, (690, y + 30), scaled)
            if case == 'magnificent_maid':
                slim = next(r for r in manifest if r['archive_entry'].endswith('/armor/skin/magnificent_maid_slim.png'))
                im = Image.open(ROOT / slim['local']).convert('RGBA')
                scaled = im.resize((im.width * 2, im.height * 2), Image.Resampling.NEAREST)
                sheet.paste(scaled, (690, y + 230), scaled)
        sheet.save(OUT / 'native-reference-sheet.png')
    save('source-manifest.json', {
        'repository': 'https://github.com/MaxBogomol/WizardsReborn',
        'commit': '7ba78764cf6b4b0ca60e39722ca1452f7bd7f66b',
        'archive': str(ARCHIVE.relative_to(ROOT)), 'archive_sha256': sha(ARCHIVE.read_bytes()),
        'scope': 'Three complete cosmetic configurations, not new registered armor items; slim is same design',
        'entries': manifest,
    })
    save('protected-after-collection.json', check_protected())
    print(json.dumps({'folder': str(OUT), 'entries': len(manifest),
                      'native_png': sum(r['local'].endswith('.png') for r in manifest)}, ensure_ascii=False))

if __name__ == '__main__':
    main()
