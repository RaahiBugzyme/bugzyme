"""Reject heavyweight model packages in the cloud-only build."""
from importlib.metadata import distributions
import json
from pathlib import Path
import sys

names = {d.metadata['Name'].lower().replace('_', '-') for d in distributions()}
forbidden = sorted(name for name in names if name.startswith('nvidia-') or name in {
    'torch', 'torchvision', 'torchaudio', 'triton', 'pytorch-triton',
    'sentence-transformers', 'transformers',
})
if forbidden:
    raise SystemExit('Cloud deployment contains local ML packages: ' + ', '.join(forbidden))
import numpy as np
import scipy.linalg
import sklearn
assert scipy.linalg.norm(np.ones(3)) > 0
assert 'torch' not in sys.modules and 'sentence_transformers' not in sys.modules
print('Cloud-only package guard and numerical imports passed')
catalog = json.loads((Path(__file__).resolve().parents[1] / 'app/resources/journey-catalog.json').read_text(encoding='utf-8'))
assert {p['id'] for p in catalog['purposes']} == {'dating', 'long_term', 'marriage', 'friendship', 'friendship_online', 'travel', 'exploring'} and catalog['steps'], 'Journey catalog is missing from the backend build'
print('Journey runtime catalog packaged')
