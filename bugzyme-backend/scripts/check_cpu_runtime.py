"""Fail the build if pip resolved a GPU stack. Does not load application config."""
from importlib.metadata import distributions, version


def main():
    names = {d.metadata['Name'].lower().replace('_', '-') for d in distributions()}
    forbidden = sorted(n for n in names if n.startswith('nvidia-') or n in {'triton', 'pytorch-triton'})
    if forbidden:
        raise SystemExit('Unexpected GPU packages: ' + ', '.join(forbidden))
    import torch

    if torch.version.cuda is not None or torch.version.hip is not None:
        raise SystemExit('GPU-enabled torch build detected')
    # Exercise numerical ABI compatibility without fetching any model.
    import numpy as np
    import scipy.linalg
    import transformers
    import sentence_transformers

    assert torch.from_numpy(np.ones(3, dtype=np.float32)).sum().item() == 3
    assert scipy.linalg.norm(np.ones(3)) > 0
    for name in ('torch', 'sentence-transformers', 'transformers', 'numpy', 'scipy', 'scikit-learn', 'pandas'):
        print(f'{name}={version(name)}')
    print('CPU runtime and numerical imports passed; no models downloaded.')


if __name__ == '__main__':
    main()
