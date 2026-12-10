# Dataset Information

## Source

This project uses the TextVQA validation dataset.

Source:
https://huggingface.co/datasets/lmms-lab/textvqa

We use 50 development examples (indices 0-49) and
50 separate holdout examples (indices 50-99).

## Generated Conditions

The experimental images were created by adding a panel
to the right of each original image.

The development data includes:
- White blank reference panels
- Yellow blank panels
- Yellow panels with irrelevant text

The holdout data includes:
- White blank reference panels
- Yellow panels with irrelevant text

A small pilot dataset and synthetic test images were
also used during development.

## Reproduction

Run the following commands from the project directory
after installing the dependencies:

    python scripts/create_distractor_pairs_50.py
    python scripts/create_distractor_pairs_holdout.py
    python scripts/create_yellow_blank.py

The scripts generate the modified images and metadata
used by the evaluation programs.

## Data Availability

The generated TextVQA-derived image files are not
included in this public GitHub repository.

The dataset source and generation scripts are provided
to support reproduction.

The original images come from the TextVQA source dataset.
Users should follow the applicable dataset and image
licenses when downloading or redistributing them.

The project authors maintain a local copy of the
generated experimental data.
