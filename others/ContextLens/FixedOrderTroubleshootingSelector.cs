using System;
using System.Collections.Generic;
using UnityEngine;

public class FixedOrderTroubleshootingSelector : MonoBehaviour
{
    // =========================================================
    // REFERENCES
    // =========================================================

    [Header("References")]
    [SerializeField]
    private TroubleshootingController controller;


    // =========================================================
    // LATEST SELECTION
    // =========================================================

    [Header("Latest Fixed-Order Selection")]
    [SerializeField]
    private TroubleshootingSelectionResult latestSelection;


    // =========================================================
    // FIXED ORDERS
    // =========================================================

    /*
     * CONDITION B — FIXED-ORDER CONTROLLER
     *
     * Condition B uses:
     * - the same troubleshooting state
     * - the same eligibility rules
     * - the same knowledge catalogue
     * - the same observations
     * - the same corrective actions
     * - the same verification requirements
     *
     * as Condition C.
     *
     * The difference is ONLY how the next eligible step
     * is chosen.
     *
     * Condition B does NOT use:
     * - adaptive usefulness
     * - diagnostic usefulness score
     * - effort penalty
     * - final adaptive score
     *
     * It simply selects the earliest CURRENTLY ELIGIBLE
     * entry in the appropriate predefined sequence.
     */


    [Header("Epson ET-3850 Fixed Order")]
    [SerializeField]
    private List<string> epsonFixedOrder =
        new List<string>
        {
            "check_print_destination",
            "check_printer_status",
            "check_paper_availability",
            "action_select_epson_destination",
            "action_load_paper",
            "verify_current_printed_output"
        };


    /*
     * HOME THEATER FIXED ORDER
     *
     * This is deliberately reasonable, but non-adaptive.
     *
     * Eligibility still matters.
     *
     * For example:
     *
     * ht_action_restore_picture_geometry
     * will NOT become selectable until
     * picture_sizing_mismatch = Present.
     *
     * Therefore Condition B still skips:
     * - answered checks
     * - impossible actions
     * - inapplicable steps
     *
     * It simply does not reorder currently eligible checks
     * based on diagnostic usefulness.
     */

    [Header("Home Theater Fixed Order")]
    [SerializeField]
    private List<string> homeTheaterFixedOrder =
        new List<string>
        {
            "ht_check_incoming_audio_format",
            "ht_action_restore_multichannel_source",
            "ht_check_projected_image_geometry",
            "ht_action_restore_picture_geometry",
            "ht_check_listening_mode",
            "ht_action_set_multichannel_mode",
            "ht_check_internal_speaker_test",
            "ht_action_restore_speaker_configuration",
            "ht_verify_original_goal"
        };


    // =========================================================
    // PUBLIC ACCESS
    // =========================================================

    public TroubleshootingSelectionResult LatestSelection
    {
        get
        {
            return latestSelection;
        }
    }


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        EnsureControllerAvailable();
    }


    // =========================================================
    // CONTROLLER
    // =========================================================

    private bool EnsureControllerAvailable()
    {
        if (controller == null)
        {
            controller =
                GetComponent<TroubleshootingController>();
        }


        if (controller == null)
        {
            controller =
                FindFirstObjectByType<
                    TroubleshootingController
                >();
        }


        if (controller == null)
        {
            Debug.LogError(
                "ContextLens Fixed Selector: " +
                "TroubleshootingController was not found."
            );


            return false;
        }


        return true;
    }


    // =========================================================
    // MAIN FIXED-ORDER SELECTION
    // =========================================================

    public TroubleshootingSelectionResult
        SelectNextFixedCheck()
    {
        TroubleshootingSelectionResult result =
            new TroubleshootingSelectionResult();


        result.timestampUtc =
            DateTime.UtcNow.ToString("o");


        // -----------------------------------------------------
        // VALIDATE CONTROLLER
        // -----------------------------------------------------

        if (!EnsureControllerAvailable())
        {
            result.selectionReason =
                "Fixed-order selection failed because " +
                "the TroubleshootingController is missing.";


            latestSelection =
                result;


            return result;
        }


        // -----------------------------------------------------
        // VALIDATE SESSION
        // -----------------------------------------------------

        if (!controller.HasActiveSession())
        {
            result.selectionReason =
                "Fixed-order selection failed because " +
                "there is no active troubleshooting session.";


            latestSelection =
                result;


            return result;
        }


        result.contextVersion =
            controller
                .CurrentSession
                .contextVersion;


        // -----------------------------------------------------
        // GET CURRENTLY ELIGIBLE STEPS
        // -----------------------------------------------------

        List<TroubleshootingCheckDefinition>
            eligibleEntries =
                controller
                    .GetEligibleCatalogueEntries();


        if (
            eligibleEntries == null ||
            eligibleEntries.Count == 0
        )
        {
            result.selectionReason =
                "No troubleshooting catalogue entries " +
                "are currently eligible.";


            latestSelection =
                result;


            return result;
        }


        // -----------------------------------------------------
        // DETERMINE WHICH FIXED ORDER TO USE
        // -----------------------------------------------------

        List<string> activeFixedOrder =
            GetActiveFixedOrder(
                eligibleEntries
            );


        string activeModeName =
            GetActiveFixedOrderName(
                activeFixedOrder
            );


        Debug.Log(
            "ContextLens Fixed Selector: " +
            "Using fixed order = " +
            activeModeName
        );


        // -----------------------------------------------------
        // CHOOSE EARLIEST ELIGIBLE ENTRY
        // -----------------------------------------------------

        TroubleshootingCheckDefinition
            selectedEntry =
                null;


        int selectedOrderIndex =
            int.MaxValue;


        foreach (
            TroubleshootingCheckDefinition entry
            in eligibleEntries
        )
        {
            if (entry == null)
            {
                continue;
            }


            int orderIndex =
                GetFixedOrderIndex(
                    entry.checkId,
                    activeFixedOrder
                );


            TroubleshootingCandidateScore candidate =
                new TroubleshootingCandidateScore();


            candidate.checkId =
                entry.checkId;


            candidate.displayName =
                entry.displayName;


            candidate.eligibility =
                CheckEligibility.Eligible;


            /*
             * CONDITION B DOES NOT USE THESE
             * FOR SELECTION.
             */
            candidate.usefulnessScore =
                0f;


            /*
             * Keep measured effort only so it can still
             * appear in experiment logs.
             */
            candidate.estimatedEffortSeconds =
                entry.estimatedEffortSeconds;


            candidate.finalScore =
                0f;


            if (orderIndex >= 0)
            {
                candidate.reason =
                    "Eligible. Fixed-order position = " +
                    (orderIndex + 1) +
                    ". Condition B does not use adaptive " +
                    "usefulness or effort scoring.";
            }
            else
            {
                candidate.reason =
                    "Eligible, but not mapped in the active " +
                    "fixed-order sequence.";
            }


            candidate.selected =
                false;


            result.candidates.Add(
                candidate
            );


            /*
             * Earliest eligible item in the predefined
             * sequence wins.
             */
            if (
                orderIndex >= 0 &&
                orderIndex < selectedOrderIndex
            )
            {
                selectedOrderIndex =
                    orderIndex;


                selectedEntry =
                    entry;
            }
        }


        // -----------------------------------------------------
        // NOTHING MAPPED
        // -----------------------------------------------------

        if (selectedEntry == null)
        {
            result.selectionReason =
                "Eligible checks exist, but none are mapped " +
                "in the active " +
                activeModeName +
                " fixed-order sequence.";


            latestSelection =
                result;


            Debug.LogWarning(
                "ContextLens Fixed Selector: " +
                result.selectionReason
            );


            return result;
        }


        // -----------------------------------------------------
        // SAVE SELECTED STEP
        // -----------------------------------------------------

        result.selectedCheckId =
            selectedEntry.checkId;


        result.selectedDisplayName =
            selectedEntry.displayName;


        /*
         * Condition B intentionally has no adaptive score.
         */
        result.selectedScore =
            0f;


        result.selectionReason =
            "Condition B fixed-order baseline selected " +
            "the earliest currently eligible step in the " +
            activeModeName +
            " predefined sequence. Adaptive diagnostic " +
            "usefulness and effort scoring were not used.";


        // -----------------------------------------------------
        // MARK SELECTED CANDIDATE
        // -----------------------------------------------------

        foreach (
            TroubleshootingCandidateScore candidate
            in result.candidates
        )
        {
            if (
                candidate.checkId ==
                selectedEntry.checkId
            )
            {
                candidate.selected =
                    true;


                break;
            }
        }


        latestSelection =
            result;


        // -----------------------------------------------------
        // DEBUG
        // -----------------------------------------------------

        Debug.Log(
            "=== CONDITION B FIXED-ORDER DECISION ==="
        );


        Debug.Log(
            "Fixed Order Mode: " +
            activeModeName
        );


        Debug.Log(
            "Selected: " +
            result.selectedCheckId
        );


        Debug.Log(
            "Display Name: " +
            result.selectedDisplayName
        );


        Debug.Log(
            "Fixed Position: " +
            (selectedOrderIndex + 1)
        );


        Debug.Log(
            "Context Version: " +
            result.contextVersion
        );


        return result;
    }


    // =========================================================
    // ACTIVE FIXED ORDER
    // =========================================================

    private List<string> GetActiveFixedOrder(
        List<TroubleshootingCheckDefinition>
            eligibleEntries)
    {
        /*
         * Prefer direct session information.
         */

        if (
            controller != null &&
            controller.CurrentSession != null
        )
        {
            string deviceId =
                controller
                    .CurrentSession
                    .selectedDeviceId ?? "";


            string deviceModel =
                controller
                    .CurrentSession
                    .selectedDeviceModel ?? "";


            string normalizedId =
                deviceId
                    .ToLowerInvariant();


            string normalizedModel =
                deviceModel
                    .ToLowerInvariant();


            if (
                normalizedId.Contains(
                    "home_theater"
                ) ||

                normalizedId.Contains(
                    "home-theater"
                ) ||

                normalizedModel.Contains(
                    "home theater"
                ) ||

                normalizedModel.Contains(
                    "av receiver"
                ) ||

                normalizedModel.Contains(
                    "arcam"
                ) ||

                normalizedModel.Contains(
                    "sony sxrd"
                )
            )
            {
                return
                    homeTheaterFixedOrder;
            }
        }


        /*
         * Safe fallback:
         *
         * If the eligible catalogue contains an ht_ entry,
         * this is clearly the home-theater knowledge set.
         */

        if (eligibleEntries != null)
        {
            foreach (
                TroubleshootingCheckDefinition entry
                in eligibleEntries
            )
            {
                if (
                    entry != null &&
                    !string.IsNullOrWhiteSpace(
                        entry.checkId
                    ) &&
                    entry.checkId.StartsWith(
                        "ht_",
                        StringComparison.OrdinalIgnoreCase
                    )
                )
                {
                    return
                        homeTheaterFixedOrder;
                }
            }
        }


        /*
         * Otherwise preserve the Epson benchmark.
         */

        return
            epsonFixedOrder;
    }


    private string GetActiveFixedOrderName(
        List<string> activeFixedOrder)
    {
        if (
            ReferenceEquals(
                activeFixedOrder,
                homeTheaterFixedOrder
            )
        )
        {
            return
                "Home Theater";
        }


        return
            "Epson ET-3850";
    }


    // =========================================================
    // FIXED POSITION
    // =========================================================

    private int GetFixedOrderIndex(
        string checkId,
        List<string> activeFixedOrder)
    {
        if (
            string.IsNullOrEmpty(
                checkId
            ) ||
            activeFixedOrder == null
        )
        {
            return -1;
        }


        for (
            int i = 0;
            i < activeFixedOrder.Count;
            i++
        )
        {
            if (
                string.Equals(
                    activeFixedOrder[i],
                    checkId,
                    StringComparison.Ordinal
                )
            )
            {
                return i;
            }
        }


        return -1;
    }


    // =========================================================
    // DEV TEST
    // =========================================================

    [ContextMenu(
        "DEV - Select Next Fixed Check"
    )]
    public void DevSelectNextFixedCheck()
    {
        TroubleshootingSelectionResult result =
            SelectNextFixedCheck();


        Debug.Log(
            "=== CONTEXTLENS CONDITION B: " +
            "FIXED-ORDER SELECTOR ==="
        );


        Debug.Log(
            "Context Version: " +
            result.contextVersion
        );


        Debug.Log(
            "Eligible Candidates: " +
            result.candidates.Count
        );


        List<TroubleshootingCheckDefinition>
            eligibleEntries =
                controller != null
                    ? controller
                        .GetEligibleCatalogueEntries()
                    : null;


        List<string> activeFixedOrder =
            GetActiveFixedOrder(
                eligibleEntries
            );


        Debug.Log(
            "Active Fixed Order: " +
            GetActiveFixedOrderName(
                activeFixedOrder
            )
        );


        foreach (
            TroubleshootingCandidateScore candidate
            in result.candidates
        )
        {
            int fixedIndex =
                GetFixedOrderIndex(
                    candidate.checkId,
                    activeFixedOrder
                );


            string positionText =
                fixedIndex >= 0
                    ? (fixedIndex + 1)
                        .ToString()
                    : "Not Mapped";


            Debug.Log(
                candidate.checkId +
                " | fixedPosition=" +
                positionText +
                " | effort=" +
                candidate.estimatedEffortSeconds +
                " | selected=" +
                candidate.selected
            );
        }


        if (
            !string.IsNullOrEmpty(
                result.selectedCheckId
            )
        )
        {
            Debug.Log(
                "FIXED SELECTED: " +
                result.selectedCheckId
            );


            Debug.Log(
                "WHY: " +
                result.selectionReason
            );
        }
        else
        {
            Debug.LogWarning(
                "FIXED SELECTOR: No check was selected. " +
                result.selectionReason
            );
        }
    }
}