"""Private source maps for frame-based edits; never deletes or copies media."""
import json
import math
from pathlib import Path


def build(project, output, master):
    project = Path(project).resolve()
    data = json.loads(project.read_text(encoding='utf-8'))
    fps = float(data['fps'])
    if not math.isfinite(fps) or fps <= 0 or not data['shots']:
        raise ValueError('A positive fps and at least one shot are required')
    sources, shots = {}, []
    for shot in data['shots']:
        name, start, count = shot['source'], shot['in_frame'], shot['frames']
        if type(start) is not int or type(count) is not int or start < 0 or count < 1:
            raise ValueError('Invalid source frame range')
        pair = data['sources'][name]
        if not pair.get('original'):
            raise ValueError(f'{name}: missing original path')
        original = (project.parent / pair['original']).resolve()
        if name not in sources:
            companions = [original.with_suffix('.kalibrierung.json'), original.with_suffix('.horizont.json')]
            sources[name] = {'original': str(original), 'available': original.is_file(),
                             'proxy': str((project.parent / pair['proxy']).resolve()) if pair.get('proxy') else None,
                             'existing_sidecars': [str(p) for p in companions if p.is_file()]}
        shots.append({'source': name, 'in_frame': start, 'frames': count,
                      'start_seconds': start / fps, 'end_seconds_exclusive': (start + count) / fps})
    mix = (project.parent / data['mix']).resolve() if data.get('mix') else None
    return {'version': 1, 'kind': 'pano360-edit-source-map', 'project': str(project),
            'output': str(Path(output).resolve()), 'render': 'master' if master else 'preview',
            'fps': fps, 'project_snapshot': data, 'sources': sources, 'shots': shots,
            'mix': {'path': str(mix), 'available': mix.is_file()} if mix else None,
            'warning': 'Only covers this frame-based edit. Other passes and companion files must be checked separately. No copy, verification or deletion was performed.'}


def write_new(path, data):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')


def combine(paths):
    maps, files, missing = [], {}, []
    for p in paths:
        p = Path(p).resolve()
        data = json.loads(p.read_text(encoding='utf-8'))
        if data.get('kind') != 'pano360-edit-source-map' or data.get('version') != 1:
            raise ValueError(f'Unsupported source map: {p}')
        maps.append(str(p))
        for name, source in data['sources'].items():
            path = source['original']
            entry = files.setdefault(path, {'original': path, 'available_now': Path(path).is_file(), 'uses': [], 'sidecars': []})
            entry['uses'].extend({'output': data['output'], **shot} for shot in data['shots'] if shot['source'] == name)
            entry['sidecars'] = sorted(set(entry['sidecars']) | set(source.get('existing_sidecars', [])))
            if not entry['available_now'] and path not in missing:
                missing.append(path)
    return {'version': 1, 'kind': 'pano360-archive-inventory', 'source_maps': maps,
            'originals': list(files.values()), 'missing_originals': missing,
            'warning': 'Only supplied source maps are included. Check all reels, films, finished exports, edit projects, audio, captions and camera companion files. No backups were checked; do not delete originals.'}
