"""Add the detailed cross-zone buildings to the exported base, but only the core band.

The exporter reads tris_fx_base.pkl. detail_cross appends its detailed buildings to tris_fx.pkl,
so the tail of each layer there, past the base count, is the detail. Keep the detail whose
triangle centre is within CORE metres of the reference camera, drop the rest. Writes
tris_fx_base.pkl in place, after saving the plain version to tris_fx_plain.pkl.
"""
import os, pickle, shutil
import numpy as np

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
CORE = float(os.environ.get('CORE_R', '85'))
EYE = np.array([float(v) for v in os.environ.get('CORE_EYE', '961.7,973.1').split(',')])

base = pickle.load(open(D + 'tris_fx_base.pkl', 'rb'))
full = pickle.load(open(D + 'tris_fx.pkl', 'rb'))
shutil.copyfile(D + 'tris_fx_base.pkl', D + 'tris_fx_plain.pkl')

kept = 0; dropped = 0
for lay, v in full.items():
    if lay == 'TEX' or not isinstance(v, list):
        continue
    nb = len(base.get(lay) or [])
    out = base.setdefault(lay, [])
    for e in v[nb:]:
        P = [np.array(e[i], float) for i in range(3)]
        c = (P[0] + P[1] + P[2]) / 3.0
        if float(np.hypot(c[0] - EYE[0], c[1] - EYE[1])) <= CORE:
            out.append(tuple(e[:4]) if len(e) > 4 else e)
            kept += 1
        else:
            dropped += 1
pickle.dump(base, open(D + 'tris_fx_base.pkl', 'wb'))
print('detail kept within %.0f m: %d, dropped: %d' % (CORE, kept, dropped), flush=True)
print('base layers now', {k: len(v) for k, v in base.items() if isinstance(v, list)}, flush=True)
