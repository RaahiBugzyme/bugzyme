"""Reject heavyweight model packages in the cloud-only build."""
from importlib.metadata import distributions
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
