"""Write the same small dataset in every VTP encoding VTK supports, then check
the app's reader (app/src/vtp/parse.js) reads each one correctly.

    python test_reader.py        (needs Node and the 'vtk' Python package)
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk

APP = Path(__file__).resolve().parent.parent / 'app'


def main():
    rng = np.random.default_rng(0)
    n = 5003
    pts = rng.normal(size=(n, 3)).astype(np.float32)
    temp = rng.random(n) * 100
    vel = rng.normal(size=(n, 3)).astype(np.float32)
    pd = vtk.vtkPolyData(); P = vtk.vtkPoints(); P.SetData(numpy_to_vtk(pts, deep=True)); pd.SetPoints(P)
    verts = vtk.vtkCellArray()
    for i in range(n):
        verts.InsertNextCell(1); verts.InsertCellPoint(i)
    pd.SetVerts(verts)
    polys = vtk.vtkCellArray()
    for i in range(0, 300, 3):
        polys.InsertNextCell(3); [polys.InsertCellPoint(i + k) for k in range(3)]
    pd.SetPolys(polys)
    for name, arr in [('temperature', temp), ('velocity', vel), ('OriginalPointId', np.arange(n, dtype=np.int64))]:
        a = numpy_to_vtk(arr, deep=True); a.SetName(name); pd.GetPointData().AddArray(a)
    c = numpy_to_vtk(np.arange(pd.GetNumberOfCells(), dtype=np.float32), deep=True); c.SetName('cellid'); pd.GetCellData().AddArray(c)
    with tempfile.TemporaryDirectory() as d:
        json.dump({'n': n, 'p0': pts[0].tolist(), 'plast': pts[-1].tolist(), 't_sum': float(temp.sum()),
                   'vel_x_sum': float(vel[:, 0].sum()), 'cell_p0': (0 + n) / 2, 'cell_p4000': 4000.0},
                  open(f'{d}/expect.json', 'w'))
        variants = {
            'ascii': dict(mode='ascii'), 'bin_none': dict(mode='binary'), 'bin_zlib': dict(mode='binary', comp=1),
            'app_raw_none': dict(mode='appended'), 'app_raw_zlib': dict(mode='appended', comp=1),
            'app_b64_none': dict(mode='appended', b64=1), 'app_b64_zlib': dict(mode='appended', comp=1, b64=1),
            'h64_zlib': dict(mode='appended', comp=1, h64=1), 'big_endian': dict(mode='binary', big=1),
            'big_app_zlib': dict(mode='appended', comp=1, big=1), 'pieces3': dict(mode='appended', comp=1, pieces=3),
            'lz4': dict(mode='appended', comp=2),
        }
        for name, v in variants.items():
            w = vtk.vtkXMLPolyDataWriter(); w.SetFileName(f'{d}/{name}.vtp'); w.SetInputData(pd)
            getattr(w, {'ascii': 'SetDataModeToAscii', 'binary': 'SetDataModeToBinary', 'appended': 'SetDataModeToAppended'}[v['mode']])()
            [w.SetCompressorTypeToNone, w.SetCompressorTypeToZLib, w.SetCompressorTypeToLZ4][v.get('comp', 0)]()
            if v.get('h64'): w.SetHeaderTypeToUInt64()
            if v.get('big'): w.SetByteOrderToBigEndian()
            w.SetEncodeAppendedData(v.get('b64', 0))
            if v.get('pieces'): w.SetNumberOfPieces(v['pieces'])
            w.Write()
        r = subprocess.run(['node', str(APP / 'tests/parse.test.mjs'), d])
        sys.exit(r.returncode)


if __name__ == '__main__':
    main()
