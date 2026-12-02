using System;
using System.Collections.Generic;
using UnityEngine;

public class TroubleshootingSelector : MonoBehaviour
{
    [Header("Required Components")]
    [SerializeField]
    private TroubleshootingController controller;

    [Header("Latest Selector Decision")]
    [SerializeField]
    private TroubleshootingSelectionResult latestSelection;

    public TroubleshootingSelectionResult LatestSelection
    {
        get { return latestSelection; }
    }

    private void Awake()
    {
        if (controller == null)
        {
            controller =
                GetComponent<TroubleshootingController>();
        }

        Debug.Log(
            "ContextLens Selector: Ready."
        );
    }

    // ============================================================
    // MAIN SELECTION METHOD
    // ============================================================

    public TroubleshootingSelectionResult SelectNextCheck()
    {
        latestSelection =
            new TroubleshootingSelectionResult();

        if (
            controller == null ||
            controller.CurrentSession == null
        )
        {
            latestSelection.selectionReason =
                "No active troubleshooting session.";

            Debug.LogWarning(
                "ContextLens Selector: No active session."
            );

            return latestSelection;
        }

        List<TroubleshootingCheckDefinition> eligible =
            controller.GetEligibleCatalogueEntries();

        latestSelection.contextVersion =
            controller.CurrentSession.contextVersion;

        latestSelection.timestampUtc =
            DateTime.UtcNow.ToString("o");

        if (eligible.Count == 0)
        {
            latestSelection.selectionReason =
                "No catalogue entry is currently eligible.";

            Debug.Log(
                "ContextLens Selector: No eligible checks."
            );

            return latestSelection;
        }

        TroubleshootingCandidateScore bestCandidate =
            null;

        foreach (
            TroubleshootingCheckDefinition entry
            in eligible
        )
        {
            TroubleshootingCandidateScore candidate =
                ScoreCandidate(entry);

            latestSelection.candidates.Add(
                candidate
            );

            if (
                bestCandidate == null ||
                candidate.finalScore >
                bestCandidate.finalScore
            )
            {
                bestCandidate =
                    candidate;
            }
        }

        if (bestCandidate != null)
        {
            bestCandidate.selected = true;

            latestSelection.selectedCheckId =
                bestCandidate.checkId;

            latestSelection.selectedDisplayName =
                bestCandidate.displayName;

            latestSelection.selectedScore =
                bestCandidate.finalScore;

            latestSelection.selectionReason =
                bestCandidate.reason;
        }

        LogSelectionResult();

        return latestSelection;
    }

    // ============================================================
    // SCORE ONE CANDIDATE
    // ============================================================

    private TroubleshootingCandidateScore ScoreCandidate(
        TroubleshootingCheckDefinition entry
    )
    {
        TroubleshootingCandidateScore candidate =
            new TroubleshootingCandidateScore();

        candidate.checkId =
            entry.checkId;

        candidate.displayName =
            entry.displayName;

        candidate.eligibility =
            controller.GetCheckEligibility(entry);

        candidate.usefulnessScore =
            CalculateUsefulness(entry);

        candidate.estimatedEffortSeconds =
            entry.estimatedEffortSeconds;

        float effortPenalty =
            CalculateEffortPenalty(
                entry.estimatedEffortSeconds
            );

        candidate.finalScore =
            candidate.usefulnessScore -
            effortPenalty;

        candidate.reason =
            BuildSelectionReason(
                entry,
                candidate.usefulnessScore,
                entry.estimatedEffortSeconds,
                effortPenalty
            );

        candidate.selected =
            false;

        return candidate;
    }

    // ============================================================
    // STATE-DEPENDENT USEFULNESS
    // ============================================================

    private float CalculateUsefulness(
        TroubleshootingCheckDefinition entry
    )
    {
        if (
            entry == null ||
            controller == null ||
            controller.CurrentSession == null
        )
        {
            return 0f;
        }

        // --------------------------------------------------------
        // DIAGNOSTIC CHECK
        //
        // Diagnostic usefulness depends on whether the check can
        // reduce a CURRENT unknown.
        // --------------------------------------------------------
        if (
            entry.stepType ==
            TroubleshootingStepType.DiagnosticCheck
        )
        {
            return CalculateDiagnosticUsefulness(
                entry
            );
        }

        // --------------------------------------------------------
        // CORRECTIVE ACTION
        //
        // An eligible corrective action means the corresponding
        // fault has already been established as Present.
        // --------------------------------------------------------
        if (
            entry.stepType ==
            TroubleshootingStepType.CorrectiveAction
        )
        {
            return 20f;
        }

        // --------------------------------------------------------
        // FUNCTIONAL VERIFICATION
        //
        // This only becomes eligible after the supported
        // conditions are cleared.
        // --------------------------------------------------------
        if (
            entry.stepType ==
            TroubleshootingStepType.FunctionalVerification
        )
        {
            return 30f;
        }

        return 0f;
    }

    // ============================================================
    // DIAGNOSTIC USEFULNESS
    //
    // Current bounded policy:
    //
    // 1. Find which condition the check can update.
    // 2. Confirm that condition is still Unknown.
    // 3. Examine the possible outcomes.
    //
    // A check that can distinguish both:
    //      Present
    //      Absent
    //
    // receives more usefulness because it can directly resolve
    // the uncertainty.
    //
    // A check whose possible outcomes include Unknown receives a
    // lower score because the check may still leave us uncertain.
    // ============================================================

    private float CalculateDiagnosticUsefulness(
        TroubleshootingCheckDefinition entry
    )
    {
        string affectedConditionId =
            GetAffectedConditionId(entry);

        if (
            string.IsNullOrEmpty(
                affectedConditionId
            )
        )
        {
            return 0f;
        }

        SupportedConditionState condition =
            FindCurrentCondition(
                affectedConditionId
            );

        if (condition == null)
        {
            return 0f;
        }

        // If the condition is already known, this diagnostic
        // check should not provide additional diagnostic value.
        if (
            condition.presence !=
            ConditionPresence.Unknown
        )
        {
            return 0f;
        }

        bool canShowPresent =
            false;

        bool canShowAbsent =
            false;

        bool canRemainUnknown =
            false;

        foreach (
            TroubleshootingPossibleResult result
            in entry.possibleResults
        )
        {
            if (
                result.affectedConditionId !=
                affectedConditionId
            )
            {
                continue;
            }

            if (
                result.resultingPresence ==
                ConditionPresence.Present
            )
            {
                canShowPresent =
                    true;
            }

            if (
                result.resultingPresence ==
                ConditionPresence.Absent
            )
            {
                canShowAbsent =
                    true;
            }

            if (
                result.resultingPresence ==
                ConditionPresence.Unknown
            )
            {
                canRemainUnknown =
                    true;
            }
        }

        // Base value because this check addresses
        // a currently unknown supported condition.
        float usefulness =
            5f;

        // Strong diagnostic value:
        // the check can directly distinguish fault present
        // versus fault absent.
        if (
            canShowPresent &&
            canShowAbsent
        )
        {
            usefulness +=
                10f;
        }
        else if (
            canShowPresent ||
            canShowAbsent
        )
        {
            // The check provides useful evidence,
            // but may not completely resolve the condition.
            usefulness +=
                5f;
        }

        // If one possible outcome still leaves the condition
        // unknown, reduce the expected diagnostic usefulness.
        if (canRemainUnknown)
        {
            usefulness -=
                2f;
        }

        if (usefulness < 0f)
        {
            usefulness =
                0f;
        }

        return usefulness;
    }

    // ============================================================
    // EFFORT PENALTY
    //
    // Still inactive until dry-run calibration.
    // ============================================================

    private float CalculateEffortPenalty(
        float estimatedEffortSeconds
    )
    {
        if (
            estimatedEffortSeconds <=
            0f
        )
        {
            return 0f;
        }

        return
            estimatedEffortSeconds /
            10f;
    }

    // ============================================================
    // WHY THIS CHECK?
    //
    // Explanation is built from the selector's ACTUAL policy.
    // ============================================================

    private string BuildSelectionReason(
        TroubleshootingCheckDefinition entry,
        float usefulness,
        float effortSeconds,
        float effortPenalty
    )
    {
        string reason =
            "Eligible " +
            entry.stepType +
            ". Usefulness=" +
            usefulness.ToString("0.0");

        if (
            entry.stepType ==
            TroubleshootingStepType.DiagnosticCheck
        )
        {
            string affectedConditionId =
                GetAffectedConditionId(entry);

            if (
                !string.IsNullOrEmpty(
                    affectedConditionId
                )
            )
            {
                SupportedConditionState condition =
                    FindCurrentCondition(
                        affectedConditionId
                    );

                if (condition != null)
                {
                    reason +=
                        ". Current condition " +
                        affectedConditionId +
                        "=" +
                        condition.presence;
                }
            }

            if (
                CheckCanDefinitivelyResolveCondition(
                    entry
                )
            )
            {
                reason +=
                    ". This check can distinguish Present versus Absent";
            }
            else
            {
                reason +=
                    ". This check may provide evidence but may not completely resolve the uncertainty";
            }
        }

        if (
            entry.stepType ==
            TroubleshootingStepType.CorrectiveAction
        )
        {
            reason +=
                ". A supported fault is currently established and this action can address it";
        }

        if (
            entry.stepType ==
            TroubleshootingStepType.FunctionalVerification
        )
        {
            reason +=
                ". All tracked supported conditions are clear, so the original task now requires verification";
        }

        if (effortSeconds > 0f)
        {
            reason +=
                ". Estimated effort=" +
                effortSeconds.ToString("0.0") +
                " seconds" +
                ", effort penalty=" +
                effortPenalty.ToString("0.0");
        }
        else
        {
            reason +=
                ". Effort estimate not yet calibrated";
        }

        if (
            !string.IsNullOrEmpty(
                entry.purpose
            )
        )
        {
            reason +=
                ". Purpose: " +
                entry.purpose;
        }

        return reason;
    }

    // ============================================================
    // HELPER:
    // Can this diagnostic check produce both definitive states?
    // ============================================================

    private bool CheckCanDefinitivelyResolveCondition(
        TroubleshootingCheckDefinition entry
    )
    {
        string affectedConditionId =
            GetAffectedConditionId(entry);

        if (
            string.IsNullOrEmpty(
                affectedConditionId
            )
        )
        {
            return false;
        }

        bool hasPresent =
            false;

        bool hasAbsent =
            false;

        foreach (
            TroubleshootingPossibleResult result
            in entry.possibleResults
        )
        {
            if (
                result.affectedConditionId !=
                affectedConditionId
            )
            {
                continue;
            }

            if (
                result.resultingPresence ==
                ConditionPresence.Present
            )
            {
                hasPresent =
                    true;
            }

            if (
                result.resultingPresence ==
                ConditionPresence.Absent
            )
            {
                hasAbsent =
                    true;
            }
        }

        return
            hasPresent &&
            hasAbsent;
    }

    // ============================================================
    // FIND CURRENT CONDITION
    // ============================================================

    private SupportedConditionState FindCurrentCondition(
        string conditionId
    )
    {
        if (
            controller == null ||
            controller.CurrentSession == null
        )
        {
            return null;
        }

        foreach (
            SupportedConditionState condition
            in controller.CurrentSession.supportedConditions
        )
        {
            if (
                condition.conditionId ==
                conditionId
            )
            {
                return condition;
            }
        }

        return null;
    }

    // ============================================================
    // GET AFFECTED CONDITION
    // ============================================================

    private string GetAffectedConditionId(
        TroubleshootingCheckDefinition entry
    )
    {
        if (
            entry == null ||
            entry.possibleResults == null
        )
        {
            return "";
        }

        foreach (
            TroubleshootingPossibleResult result
            in entry.possibleResults
        )
        {
            if (
                !string.IsNullOrEmpty(
                    result.affectedConditionId
                )
            )
            {
                return
                    result.affectedConditionId;
            }
        }

        return "";
    }

    // ============================================================
    // LOGGING
    // ============================================================

    private void LogSelectionResult()
    {
        Debug.Log(
            "===== CONTEXTLENS SELECTOR DECISION ====="
        );

        foreach (
            TroubleshootingCandidateScore candidate
            in latestSelection.candidates
        )
        {
            Debug.Log(
                candidate.checkId +
                " | usefulness=" +
                candidate.usefulnessScore +
                " | effort=" +
                candidate.estimatedEffortSeconds +
                " | finalScore=" +
                candidate.finalScore +
                " | selected=" +
                candidate.selected
            );
        }

        Debug.Log(
            "SELECTED: " +
            latestSelection.selectedCheckId
        );

        Debug.Log(
            "WHY: " +
            latestSelection.selectionReason
        );

        Debug.Log(
            "Context Version: " +
            latestSelection.contextVersion
        );

        Debug.Log(
            "========================================"
        );
    }

    // ============================================================
    // DEVELOPMENT TEST
    // ============================================================

    [ContextMenu("DEV - Select Next Check")]
    private void DevSelectNextCheck()
    {
        SelectNextCheck();
    }
}