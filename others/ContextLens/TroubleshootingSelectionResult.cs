using System;
using System.Collections.Generic;

// Stores how one candidate was evaluated by the selector.
[Serializable]
public class TroubleshootingCandidateScore
{
    // Example:
    // "check_print_destination"
    public string checkId;

    // Human-readable name.
    public string displayName;

    // Whether this entry was actually eligible.
    public CheckEligibility eligibility;

    // How useful this check is expected to be for reducing
    // the remaining diagnostic uncertainty.
    //
    // We will calculate this later.
    public float usefulnessScore;

    // Estimated effort from the catalogue.
    //
    // This is a planning estimate, NOT measured completion time.
    public float estimatedEffortSeconds;

    // Final score calculated by the selector.
    //
    // Later this will combine usefulness and effort.
    public float finalScore;

    // Human-readable explanation generated directly from
    // the selector's actual data.
    //
    // Example:
    // "Selected because both printer conditions are still unknown
    // and this check can distinguish the destination condition."
    public string reason;

    // True only for the final selected candidate.
    public bool selected;
}

// Represents one complete selector decision.
[Serializable]
public class TroubleshootingSelectionResult
{
    // Which check/action was selected.
    public string selectedCheckId;

    public string selectedDisplayName;

    // The score of the selected check.
    public float selectedScore;

    // Short explanation shown later in:
    // "Why this check?"
    public string selectionReason;

    // Controller context when this decision was made.
    //
    // This will help us reject stale decisions later.
    public int contextVersion;

    // All candidates considered during this decision.
    public List<TroubleshootingCandidateScore> candidates;

    // Timestamp for logging/evaluation.
    public string timestampUtc;

    public TroubleshootingSelectionResult()
    {
        candidates =
            new List<TroubleshootingCandidateScore>();

        selectedCheckId = "";
        selectedDisplayName = "";
        selectedScore = 0f;
        selectionReason = "";
        contextVersion = 0;
        timestampUtc = "";
    }
}