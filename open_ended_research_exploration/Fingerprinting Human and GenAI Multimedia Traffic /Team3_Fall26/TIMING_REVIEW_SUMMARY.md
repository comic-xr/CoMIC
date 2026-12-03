# Team 15 - speech timing annotations

100 matching timing files have been updated with actual automatic speech intervals, not recording-metadata placeholders.

## Method and accuracy

- Time zero is the beginning of each video.
- Local Whisper base.en word timestamps; question texts matched in order.
- Skipped sections were reprocessed and four turn-structure exceptions were checked against transcript content.
- All intervals are automatic estimates requiring listening review; they are not frame-accurate or manually verified.
- Answer intervals include pauses. Transcripts may include recognition errors, acknowledgements or incidental speech.
- Original capture/video files are unchanged. Earlier timing templates are backed up in the project analysis folder.

## Exceptions to review

| Capture | Video | Finding |
|---|---|---|
| audio7_redo.pcapng | IMG_1813.MOV | Question 1 was split by an AI acknowledgement; question 2 was asked before the substantive answer to question 1. This call does not follow clean alternating turns. |
| Audio4HTH.pcapng | IMG_6722.MOV | Question 4 was not detected in the available recording; check the video before treating this as a four-question call. |
| Audio24HTH.pcapng | IMG_6797.MOV | Question 2 is paraphrased rather than the identical prerecorded wording. Post-call speech around 02:45 is excluded from answer 4. |
| audio40.pcapng | IMG_6824.MOV | Question 2 is split/interleaved with AI speech; answer 1 and its first fragment overlap. Boundary estimates require listening review. Trailing unrelated speech excluded from answer 4. |

## Validation

All 100 timing files have valid positive start/end intervals and question/response entries. Question 4 / answer 4 in Audio4HTH is explicitly not reliably identified, rather than fabricated. Some files contain multiple intervals for the same question/answer because speech was split or interleaved.
