"""Acquire or resume the faculty URLs recorded from the user's source file."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from swpurag.collect import acquire

folder = ROOT / 'samples/scs-faculty'
pages, issues = acquire(json.loads((folder / 'plan.json').read_text(encoding='utf-8')),
    json.loads((folder / 'profile.json').read_text(encoding='utf-8')), ROOT / 'data', folder,
    json.loads((folder / 'seed-captures.json').read_text(encoding='utf-8')))
print('Admitted', len(pages), 'Issues', len(issues))
