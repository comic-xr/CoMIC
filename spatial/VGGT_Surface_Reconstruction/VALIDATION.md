# Software verification

The refactor was checked with focused contract tests and accepted plot data.

| Check | Result |
| --- | --- |
| Existing source-selection, preparation, package, and HTTP integration tests | 17 passed |
| Input CLI dependency, receipt, and cleanup tests | 4 passed |
| Shared service input and event-publication tests | 11 passed |
| Figure import, data-contract, and output-path tests | 6 passed |
| Refactored numerical figures | All 7 PNGs match the accepted figures pixel for pixel |
| Native adapter calls and arguments | Preserved across the shared-helper extraction |
| Original experiment source | 97 Python files parse; controller help and ZIP integrity pass |
| Maintained source package | 18 tests passed; 1 optional historical comparison skipped |
| Presentation | 8 slides visually inspected; 7 editable tables; layout, integrity, fonts, and first-party re-import passed |
| Submission language | English documentation, source comments, data labels, report text, slide text/notes, filenames, and nested archive text checked |

The event tests cover valid publication, failed serialization followed by a
valid retry, and preservation of an event published by a competing writer.
The received-input tests cover changed bytes/pixels, target identities,
ordering, symlinks, and undeclared files.

The seven figures were regenerated once to validate the plotting refactor.
Model inference, GPU experiments, and quality metrics were not rerun.
The report retains its existing source and graphical assets.

The complete native experiment pipeline requires its external runtimes,
checkpoints, scene data, and full run configurations. Local software tests
do not establish end-to-end reproduction of the measured corpus.
