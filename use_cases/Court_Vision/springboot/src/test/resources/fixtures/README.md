# src/test/resources/fixtures

Bash scripts that imitate the two external programs the upload pipeline
runs, so `CppVideoProcessorTest` and `LiveRecordingPreparerTest` exercise
the real `ProcessBuilder`, timeout, exit-code and file-reading code with no
GPU, CUDA, TensorRT, Node or FFmpeg. The tests point the processor at these
paths (for example `src/test/resources/fixtures/fake-cpp-binary.sh`), so
they are run from `springboot/` and need `bash`.

Detector stand-ins follow `follow_through_batch_gpu`'s arguments: `$1` the
input video, `$2` the telemetry JSONL to write.

| Script | Behaviour |
| --- | --- |
| `fake-cpp-binary.sh` | Writes a small valid telemetry stream (metadata, frames, one make, one miss) and exits 0 |
| `fake-cpp-binary-fail.sh` | Exits 1 with a message on stderr, no output |
| `fake-cpp-binary-hang.sh` | Sleeps 60 s, for the timeout path |
| `fake-cpp-binary-no-output.sh` | Deletes the output file and exits 0 |

Preparation-script stand-ins follow `prepare-playback.ts`'s arguments:
`$1` the input video, `$2` the telemetry JSONL, `$3` the thumbnail path,
`$4` the playback-copy path. None of them writes to `$1`.

| Script | Behaviour |
| --- | --- |
| `fake-prepare.sh` | Writes the thumbnail only: the browser can already play the upload |
| `fake-prepare-with-playback.sh` | Writes the thumbnail and a playback copy, as for HEVC from a phone |
| `fake-prepare-no-thumbnail.sh` | Exits 0 having written nothing |
| `fake-prepare-fail.sh` | Exits 1 with a message on stderr |
| `fake-prepare-hang.sh` | Closes its output and sleeps 30 s, for the timeout path |

To run the tests that use them, from `springboot/`:

```bash
./mvnw test -Dtest='CppVideoProcessorTest,LiveRecordingPreparerTest'
```
