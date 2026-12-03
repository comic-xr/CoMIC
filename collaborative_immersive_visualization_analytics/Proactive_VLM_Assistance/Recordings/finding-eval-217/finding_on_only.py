"""Runs the Finding eval's replays with row Findings on only, from the agent code at argv[1], over the graded offers
at argv[2], into argv[3]/samples.jsonl, at concurrency argv[4]. For comparing two versions of the row Findings
prompt (#217), whose off setting is the same."""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from sidecar.tests import offer_eval as oe  # noqa: E402

oe.ROW_FINDINGS = (True,)
out = Path(sys.argv[3])
assert not (out / "samples.jsonl").exists(), "already holds a run"
out.mkdir(parents=True, exist_ok=True)
offers = oe.offers_to_replay(Path(sys.argv[2]))
assert offers, "no offer to replay"
print("code", oe.__file__, "offers", len(offers), flush=True)
samples = oe.measure_findings(offers, oe.finding_model(), samples_file=out / "samples.jsonl",
                              concurrency=int(sys.argv[4]))
print("done", len(samples), "runs; timed out:", oe.share(oe.finding_timeouts(samples)))
