"""Nothing in the agent reads the Dataset's CSV, the labels or the offer eval's offline-only files during a session
(#89, #104, ADR 0005): the sidecar's own code never names a CSV, the Spec folders' data, the scoring tools or their
sheets, an offer eval case's Marks (`marks.json`), the PNG of its front Chart Projection they're drawn on
(`front-projection.png`) or its Reference Region, or a reference picture (`reference-regions/<case>.png`, drawn by
`reference_pictures.py`) (#106). Scoring and the offer eval run offline, and only they read them: the report, after
the session, and the offer eval's arm preparation (`attention_pictures.py`), which reads a case's `marks.json` and
`front-projection.png`, eval-side, to draw the picture the posted request names (#130). The sidecar is sent that
picture and still reads neither file, so the guard on its sources stays as it is."""

import re
from pathlib import Path
from typing import Iterable, List

SIDECAR = Path(__file__).resolve().parents[2] / "sidecar"
FORBIDDEN = re.compile(r"\.csv|DxRData|scoring|findings\.csv|numbers\.csv|true_or_false|true_value|marks\.json|"
                       r"front-projection\.png|reference[-_ ]?(?:regions?|pictures?)", re.IGNORECASE)


def sidecar_sources() -> List[Path]:
    """The sidecar's own code, which runs in a session; its tests, the evals among them, run only offline."""
    return [p for p in SIDECAR.rglob("*.py") if "tests" not in p.relative_to(SIDECAR).parts]


def named(sources: Iterable[Path], root: Path) -> List[str]:
    """Each offline-only thing a source names, as `<file>: <what it names>`."""
    return [str(p.relative_to(root)) + ": " + m.group() for p in sources
            for m in FORBIDDEN.finditer(p.read_text(encoding="utf-8"))]


def test_the_sidecar_never_names_a_csv_the_data_folder_the_labels_or_a_reference_region():
    sources = sidecar_sources()
    assert sources

    assert named(sources, SIDECAR) == []


def test_naming_a_cases_marks_its_reference_region_or_a_reference_picture_is_caught(tmp_path):
    source = tmp_path / "leak.py"
    source.write_text('MARKS = case / "marks.json"\n'
                      'RULE = about["reference_region"]\n'
                      'PICTURE = results / "reference-regions" / "sweeping-over-a-cluster.png"\n'
                      'FRONT = case / "front-projection.png"\n'
                      'from .tests.reference_pictures import case_reference_picture\n', encoding="utf-8")

    assert named([source], tmp_path) == ["leak.py: marks.json", "leak.py: reference_region",
                                         "leak.py: reference-regions", "leak.py: front-projection.png",
                                         "leak.py: reference_pictures", "leak.py: reference_picture"]
