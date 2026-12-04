# slides

The final presentation for CS 692 (10 slides), the companion to the
[final report](../report/README.md).

| File | What it is |
| --- | --- |
| [`FollowThrough-Final-Presentation.pptx`](FollowThrough-Final-Presentation.pptx) | The deck, editable in PowerPoint, Keynote or LibreOffice Impress |
| [`FollowThrough-Final-Presentation.pdf`](FollowThrough-Final-Presentation.pdf) | The same deck as a PDF, for viewing without an office suite |

| # | Slide |
| --- | --- |
| 1 | Title: Real-Time Basketball Performance Analysis Using Monocular Computer Vision |
| 2 | Research question and evaluation levers |
| 3 | System under test and reference configuration |
| 4 | Experimental design and measurement protocol |
| 5 | Latency: only 80 of 432 configurations sustain 60 fps |
| 6 | Model accuracy: detectors vary little, court models vary widely |
| 7 | Telemetry fidelity: no real-time configuration detects all five shots |
| 8 | Key finding: the shot state machine is the binding constraint |
| 9 | Combined ranking: the larger pose models at 640 lead |
| 10 | Conclusion: real-time AR feedback is feasible on an affordable GPU |

The charts are the sweep's figures from
[research/sweep/results/](../research/sweep/results/README.md); how to
reproduce them is described there and in [report/](../report/README.md).

To re-export the PDF from the deck: `soffice --headless --convert-to pdf FollowThrough-Final-Presentation.pptx`
(LibreOffice).
