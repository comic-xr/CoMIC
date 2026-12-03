# DXR, vendored

`Assets/DxR/` is DXR (Sicat et al., IEEE VIS 2018), copied unmodified from upstream:

- Repository: https://github.com/ronellsicat/DxR
- Branch: `standalone` (merged PR #7, "Update to Unity 2021 using XR Interaction Toolkit")
- Commit: `719883fea97ab93b016e128ac88f9b04dc0d3e3a`

Every file under `Assets/DxR/`, and `Assets/DxR.meta`, is byte-identical to that commit (`.gitattributes` turns off line-ending conversion for them). Don't edit them, and don't add files there: our code reaches DXR from outside the folder.

Left out, as PR #7 advises: the sample scenes (`Assets/Samples/`), the XR and XRI setup folders (`Assets/XR/`, `Assets/XRI/`), and the example data and specs in `Assets/StreamingAssets/DxRData/` and `DxRSpecs/` (the two folders and their `.meta` files are kept, since DXR lists the data folder on every Chart). DXR's tags are copied into `ProjectSettings/TagManager.asset`, and the packages its code uses are in `Packages/manifest.json`.

DXR must stay at exactly `Assets/DxR/`: in the editor it lists `Assets/DxR/Resources/Marks` by that path.

## License

MIT License

Copyright (c) 2017 ronellsicat

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
