using System;
using System.Reflection;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

public class ContextLensTroubleshootingUIActions : MonoBehaviour
{
    [Header("Core References")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;

    [SerializeField]
    private ContextLensAIBaselineController aiBaselineController;

    [SerializeField]
    private ContextLensTroubleshootingUI troubleshootingUI;


    [Header("Buttons")]
    [SerializeField]
    private Button doneButton;

    [SerializeField]
    private Button cannotTellButton;

    [SerializeField]
    private Button nextCheckButton;


    [Header("Interaction State")]
    [SerializeField]
    private bool resultSelectionMode = false;

    [SerializeField]
    private bool completedStateApplied = false;

    private TroubleshootingSelectionResult pendingSelection;

    private bool actionAttemptRecorded = false;


    private void Awake()
    {
        FindReferences();
        ConnectButtons();
        RestoreNormalButtonLabels();
    }


    private void Update()
    {
        if (troubleshootingController == null)
        {
            FindReferences();
        }

        if (
            troubleshootingController == null ||
            troubleshootingController.CurrentSession == null
        )
        {
            return;
        }

        if (troubleshootingController.CurrentSession.isResolved)
        {
            if (!completedStateApplied)
            {
                ApplyCompletedState();
            }

            return;
        }

        if (
            completedStateApplied &&
            !resultSelectionMode
        )
        {
            RestoreNormalButtonLabels();
        }
    }


    // =========================================================
    // REFERENCES
    // =========================================================

    private void FindReferences()
    {
        if (troubleshootingController == null)
        {
            troubleshootingController =
                GetComponent<TroubleshootingController>();
        }

        if (experimentModeController == null)
        {
            experimentModeController =
                GetComponent<ContextLensExperimentModeController>();
        }

        if (aiBaselineController == null)
        {
            aiBaselineController =
                GetComponent<ContextLensAIBaselineController>();
        }

        if (troubleshootingUI == null)
        {
            troubleshootingUI =
                GetComponent<ContextLensTroubleshootingUI>();
        }

        if (doneButton == null)
        {
            GameObject buttonObject =
                GameObject.Find("DoneButton");

            if (buttonObject != null)
            {
                doneButton =
                    buttonObject.GetComponent<Button>();
            }
        }

        if (cannotTellButton == null)
        {
            GameObject buttonObject =
                GameObject.Find("CannotTellButton");

            if (buttonObject != null)
            {
                cannotTellButton =
                    buttonObject.GetComponent<Button>();
            }
        }

        if (nextCheckButton == null)
        {
            GameObject buttonObject =
                GameObject.Find("NextCheckButton");

            if (buttonObject != null)
            {
                nextCheckButton =
                    buttonObject.GetComponent<Button>();
            }
        }
    }


    // =========================================================
    // BUTTON CONNECTIONS
    // =========================================================

    private void ConnectButtons()
    {
        if (doneButton != null)
        {
            doneButton.onClick.AddListener(
                HandleDonePressed
            );
        }

        if (cannotTellButton != null)
        {
            cannotTellButton.onClick.AddListener(
                HandleCannotTellPressed
            );
        }

        if (nextCheckButton != null)
        {
            nextCheckButton.onClick.AddListener(
                HandleNextCheckPressed
            );
        }
    }


    // =========================================================
    // SESSION STATE
    // =========================================================

    private bool IsSessionResolved()
    {
        return
            troubleshootingController != null &&
            troubleshootingController.CurrentSession != null &&
            troubleshootingController.CurrentSession.isResolved;
    }


    private void ApplyCompletedState()
    {
        completedStateApplied = true;
        resultSelectionMode = false;
        pendingSelection = null;
        actionAttemptRecorded = false;

        SetButtonLabel(
            doneButton,
            "Troubleshooting complete"
        );

        SetButtonLabel(
            cannotTellButton,
            "Goal verified"
        );

        SetButtonLabel(
            nextCheckButton,
            "Session complete"
        );

        if (doneButton != null)
        {
            doneButton.interactable = false;
        }

        if (cannotTellButton != null)
        {
            cannotTellButton.interactable = false;
        }

        if (nextCheckButton != null)
        {
            nextCheckButton.interactable = false;
        }

        Debug.Log(
            "ContextLens UI Actions: Session completed."
        );
    }


    // =========================================================
    // CURRENT SELECTION
    // =========================================================

    private TroubleshootingSelectionResult GetCurrentSelection()
    {
        if (experimentModeController == null)
        {
            FindReferences();
        }

        if (
            experimentModeController != null &&
            experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline
        )
        {
            if (
                aiBaselineController != null &&
                aiBaselineController.LatestSelection != null
            )
            {
                return aiBaselineController.LatestSelection;
            }
        }

        if (
            experimentModeController != null &&
            experimentModeController.LatestSelection != null
        )
        {
            return experimentModeController.LatestSelection;
        }

        if (
            aiBaselineController != null &&
            aiBaselineController.LatestSelection != null
        )
        {
            return aiBaselineController.LatestSelection;
        }

        return null;
    }


    // =========================================================
    // BUTTON HANDLERS
    // =========================================================

    public void HandleDonePressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();
            return;
        }

        if (resultSelectionMode)
        {
            RecordPrimaryResult();
            return;
        }

        pendingSelection =
            GetCurrentSelection();

        if (
            pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            )
        )
        {
            Debug.LogWarning(
                "ContextLens UI Actions: No active troubleshooting check."
            );

            return;
        }

        if (
            IsCorrectiveAction(
                pendingSelection.selectedCheckId
            )
        )
        {
            RecordActionAttemptIfNeeded();
        }

        EnterResultSelectionMode();
    }


    public void HandleCannotTellPressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();
            return;
        }

        if (resultSelectionMode)
        {
            RecordSecondaryResult();
            return;
        }

        pendingSelection =
            GetCurrentSelection();

        if (
            pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            )
        )
        {
            return;
        }

        RecordUncertainResult();
    }


    public void HandleNextCheckPressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();
            return;
        }

        if (resultSelectionMode)
        {
            RecordUncertainResult();
            return;
        }

        if (experimentModeController == null)
        {
            FindReferences();
        }

        if (experimentModeController == null)
        {
            return;
        }

        InvokeContextMenuCommand(
            experimentModeController,
            "DEV - Select Next Step Using Active Condition"
        );
    }


    // =========================================================
    // RESULT LABELS
    // =========================================================

    private void EnterResultSelectionMode()
    {
        if (pendingSelection == null)
        {
            return;
        }

        resultSelectionMode = true;

        string checkId =
            pendingSelection.selectedCheckId;

        switch (checkId)
        {
            case "ht_check_incoming_audio_format":

                SetButtonLabel(
                    doneButton,
                    "Multichannel shown"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Stereo / 2-channel"
                );

                break;


            case "ht_action_restore_multichannel_source":

                SetButtonLabel(
                    doneButton,
                    "Multichannel restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still stereo"
                );

                break;


            case "ht_check_projected_image_geometry":

                SetButtonLabel(
                    doneButton,
                    "Picture size correct"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Picture too small"
                );

                break;


            case "ht_action_restore_picture_geometry":

                SetButtonLabel(
                    doneButton,
                    "Picture restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still wrong size"
                );

                break;


            case "ht_check_listening_mode":

                SetButtonLabel(
                    doneButton,
                    "Mode is correct"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Wrong listening mode"
                );

                break;


            case "ht_action_set_multichannel_mode":

                SetButtonLabel(
                    doneButton,
                    "Surround mode restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still wrong mode"
                );

                break;


            case "ht_check_internal_speaker_test":

                SetButtonLabel(
                    doneButton,
                    "Speaker test passes"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Speaker test fails"
                );

                break;


            case "ht_action_restore_speaker_configuration":

                SetButtonLabel(
                    doneButton,
                    "Speaker setup restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still speaker issue"
                );

                break;


            case "ht_verify_original_goal":

                SetButtonLabel(
                    doneButton,
                    "Picture + surround work"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Problem still present"
                );

                break;


            default:

                SetButtonLabel(
                    doneButton,
                    "Observed / successful"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Problem still present"
                );

                break;
        }

        SetButtonLabel(
            nextCheckButton,
            "Not sure"
        );
    }


    private void RestoreNormalButtonLabels()
    {
        completedStateApplied = false;
        resultSelectionMode = false;

        SetButtonLabel(
            doneButton,
            "I checked it"
        );

        SetButtonLabel(
            cannotTellButton,
            "Not sure"
        );

        SetButtonLabel(
            nextCheckButton,
            "Next check"
        );

        if (doneButton != null)
        {
            doneButton.interactable = true;
        }

        if (cannotTellButton != null)
        {
            cannotTellButton.interactable = true;
        }

        if (nextCheckButton != null)
        {
            nextCheckButton.interactable = true;
        }
    }


    // =========================================================
    // SUCCESS / PRIMARY RESULT
    // =========================================================

    private void RecordPrimaryResult()
    {
        if (!EnsurePendingSelection())
        {
            return;
        }

        string checkId =
            pendingSelection.selectedCheckId;

        string evidence =
            BuildEvidenceReference(
                checkId,
                "primary_result"
            );


        switch (checkId)
        {
            case "ht_check_incoming_audio_format":

                troubleshootingController.RecordObservation(
                    "incoming_audio_format",
                    "multichannel",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "source_not_multichannel",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "ht_action_restore_multichannel_source":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Success,
                    evidence,
                    "source_not_multichannel",
                    ConditionPresence.Absent
                );

                troubleshootingController.RecordObservation(
                    "incoming_audio_format",
                    "multichannel_after_source_restore",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_projected_image_geometry":

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "correct",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "picture_sizing_mismatch",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "ht_action_restore_picture_geometry":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Success,
                    evidence,
                    "picture_sizing_mismatch",
                    ConditionPresence.Absent
                );

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "restored",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_listening_mode":

                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "appropriate",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "listening_mode_mismatch",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "ht_action_set_multichannel_mode":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Success,
                    evidence,
                    "listening_mode_mismatch",
                    ConditionPresence.Absent
                );

                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "multichannel_restored",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_internal_speaker_test":

                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "pass",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "speaker_path_issue",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "ht_action_restore_speaker_configuration":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Success,
                    evidence,
                    "speaker_path_issue",
                    ConditionPresence.Absent
                );

                troubleshootingController.RecordObservation(
                    "speaker_configuration",
                    "restored",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_verify_original_goal":

                troubleshootingController.RecordGoalVerification(
                    true,
                    evidence,
                    "Full-size projected video and multichannel surround audio were verified."
                );

                break;


            default:

                Debug.LogWarning(
                    "ContextLens UI Actions: No primary mapping for " +
                    checkId
                );

                break;
        }

        FinishResultRecording();
    }


    // =========================================================
    // FAILURE / PROBLEM PRESENT
    // =========================================================

    private void RecordSecondaryResult()
    {
        if (!EnsurePendingSelection())
        {
            return;
        }

        string checkId =
            pendingSelection.selectedCheckId;

        string evidence =
            BuildEvidenceReference(
                checkId,
                "secondary_result"
            );


        switch (checkId)
        {
            case "ht_check_incoming_audio_format":

                troubleshootingController.RecordObservation(
                    "incoming_audio_format",
                    "stereo_or_non_multichannel",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "source_not_multichannel",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "ht_action_restore_multichannel_source":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Failure,
                    evidence,
                    "source_not_multichannel",
                    ConditionPresence.Present
                );

                break;


            case "ht_check_projected_image_geometry":

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "incorrect",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "picture_sizing_mismatch",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "ht_action_restore_picture_geometry":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Failure,
                    evidence,
                    "picture_sizing_mismatch",
                    ConditionPresence.Present
                );

                break;


            case "ht_check_listening_mode":

                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "mismatch",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "listening_mode_mismatch",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "ht_action_set_multichannel_mode":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Failure,
                    evidence,
                    "listening_mode_mismatch",
                    ConditionPresence.Present
                );

                break;


            case "ht_check_internal_speaker_test":

                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "fail",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                troubleshootingController.SetConditionPresence(
                    "speaker_path_issue",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "ht_action_restore_speaker_configuration":

                RecordActionAttemptIfNeeded();

                troubleshootingController.RecordActionResult(
                    checkId,
                    ActionResultStatus.Failure,
                    evidence,
                    "speaker_path_issue",
                    ConditionPresence.Present
                );

                break;


            case "ht_verify_original_goal":

                troubleshootingController.RecordGoalVerification(
                    false,
                    evidence,
                    "Original Home Theater problem remains."
                );

                break;


            default:

                Debug.LogWarning(
                    "ContextLens UI Actions: No secondary mapping for " +
                    checkId
                );

                break;
        }

        FinishResultRecording();
    }


    // =========================================================
    // UNCERTAIN
    // =========================================================

    private void RecordUncertainResult()
    {
        if (!EnsurePendingSelection())
        {
            return;
        }

        string checkId =
            pendingSelection.selectedCheckId;

        string evidence =
            BuildEvidenceReference(
                checkId,
                "uncertain"
            );


        switch (checkId)
        {
            case "ht_check_incoming_audio_format":

                troubleshootingController.RecordObservation(
                    "incoming_audio_format",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                troubleshootingController.SetConditionPresence(
                    "source_not_multichannel",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            case "ht_check_projected_image_geometry":

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                troubleshootingController.SetConditionPresence(
                    "picture_sizing_mismatch",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            case "ht_check_listening_mode":

                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                troubleshootingController.SetConditionPresence(
                    "listening_mode_mismatch",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            case "ht_check_internal_speaker_test":

                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                troubleshootingController.SetConditionPresence(
                    "speaker_path_issue",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            default:

                troubleshootingController.RecordObservation(
                    "check_result_" + checkId,
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                break;
        }

        FinishResultRecording();
    }


    // =========================================================
    // ACTION ATTEMPT
    // =========================================================

    private void RecordActionAttemptIfNeeded()
    {
        if (actionAttemptRecorded)
        {
            return;
        }

        if (pendingSelection == null)
        {
            return;
        }

        string checkId =
            pendingSelection.selectedCheckId;

        if (
            checkId.StartsWith(
                "ht_action_",
                StringComparison.OrdinalIgnoreCase
            )
        )
        {
            troubleshootingController.RecordActionAttempt(
                checkId,
                pendingSelection.selectedDisplayName
            );

            actionAttemptRecorded = true;
        }
    }


    private bool IsCorrectiveAction(
        string checkId)
    {
        if (string.IsNullOrWhiteSpace(checkId))
        {
            return false;
        }

        return
            checkId.StartsWith(
                "ht_action_",
                StringComparison.OrdinalIgnoreCase
            );
    }


    // =========================================================
    // DEV: SUCCESS
    // =========================================================

    [ContextMenu(
        "DEV TEST - Complete Current Home Theater Step Successfully"
    )]
    public void DevCompleteCurrentHomeTheaterStepSuccessfully()
    {
        FindReferences();

        pendingSelection =
            GetCurrentSelection();

        if (
            pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            )
        )
        {
            Debug.LogWarning(
                "ContextLens DEV TEST: No current troubleshooting step exists."
            );

            return;
        }


        string checkId =
            pendingSelection.selectedCheckId;


        if (
            !checkId.StartsWith(
                "ht_",
                StringComparison.OrdinalIgnoreCase
            )
        )
        {
            Debug.LogWarning(
                "ContextLens DEV TEST: Current step is not a Home Theater step: " +
                checkId
            );

            pendingSelection = null;

            return;
        }


        Debug.Log(
            "=== HOME THEATER DEV TEST: COMPLETE CURRENT STEP SUCCESSFULLY ==="
        );

        Debug.Log(
            "Current Step: " +
            checkId
        );


        if (IsCorrectiveAction(checkId))
        {
            RecordActionAttemptIfNeeded();
        }


        RecordPrimaryResult();
    }


    // =========================================================
    // NEW DEV: PROBLEM PRESENT
    // =========================================================

    [ContextMenu(
        "DEV TEST - Mark Current Home Theater Check As Problem Present"
    )]
    public void DevMarkCurrentHomeTheaterCheckAsProblemPresent()
    {
        FindReferences();

        pendingSelection =
            GetCurrentSelection();


        if (
            pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            )
        )
        {
            Debug.LogWarning(
                "ContextLens DEV TEST: No current troubleshooting step exists."
            );

            return;
        }


        string checkId =
            pendingSelection.selectedCheckId;


        if (
            !checkId.StartsWith(
                "ht_check_",
                StringComparison.OrdinalIgnoreCase
            )
        )
        {
            Debug.LogWarning(
                "ContextLens DEV TEST: Current step is not a Home Theater diagnostic check: " +
                checkId
            );

            pendingSelection = null;

            return;
        }


        Debug.Log(
            "=== HOME THEATER DEV TEST: PROBLEM PRESENT ==="
        );

        Debug.Log(
            "Current Check: " +
            checkId
        );


        /*
         * Reuse the exact same result path as the
         * second UI result button.
         *
         * Examples:
         *
         * incoming audio check
         *     -> stereo / non-multichannel
         *
         * picture geometry check
         *     -> picture size mismatch
         *
         * listening mode check
         *     -> listening mode mismatch
         *
         * speaker test
         *     -> speaker-path issue
         */
        RecordSecondaryResult();
    }


    // =========================================================
    // FINISH RESULT
    // =========================================================

    private void FinishResultRecording()
    {
        if (pendingSelection != null)
        {
            Debug.Log(
                "ContextLens UI Actions: Result recorded for " +
                pendingSelection.selectedCheckId
            );
        }

        pendingSelection = null;
        actionAttemptRecorded = false;

        if (IsSessionResolved())
        {
            ApplyCompletedState();
        }
        else
        {
            RestoreNormalButtonLabels();
        }

        if (troubleshootingUI != null)
        {
            troubleshootingUI
                .DevRefreshTroubleshootingUI();
        }

        if (IsSessionResolved())
        {
            Debug.Log(
                "ContextLens UI Actions: Original troubleshooting goal verified. Session complete."
            );
        }
        else
        {
            Debug.Log(
                "ContextLens UI Actions: State updated. Select the next troubleshooting step."
            );
        }
    }


    private bool EnsurePendingSelection()
    {
        if (troubleshootingController == null)
        {
            FindReferences();
        }

        if (troubleshootingController == null)
        {
            return false;
        }

        if (pendingSelection == null)
        {
            pendingSelection =
                GetCurrentSelection();
        }

        if (
            pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            )
        )
        {
            return false;
        }

        return true;
    }


    // =========================================================
    // UI HELPERS
    // =========================================================

    private void SetButtonLabel(
        Button button,
        string label)
    {
        if (button == null)
        {
            return;
        }

        TMP_Text text =
            button.GetComponentInChildren<TMP_Text>();

        if (text != null)
        {
            text.text = label;
        }
    }


    private string BuildEvidenceReference(
        string checkId,
        string resultType)
    {
        return
            "ui_user_response_" +
            checkId +
            "_" +
            resultType;
    }


    private bool InvokeContextMenuCommand(
        MonoBehaviour component,
        string menuLabel)
    {
        if (component == null)
        {
            return false;
        }

        MethodInfo[] methods =
            component
                .GetType()
                .GetMethods(
                    BindingFlags.Instance |
                    BindingFlags.Public |
                    BindingFlags.NonPublic
                );

        foreach (
            MethodInfo method
            in methods
        )
        {
            object[] attributes =
                method.GetCustomAttributes(
                    typeof(ContextMenu),
                    true
                );

            foreach (
                object attributeObject
                in attributes
            )
            {
                ContextMenu contextMenu =
                    attributeObject as ContextMenu;

                if (
                    contextMenu != null &&
                    contextMenu.menuItem ==
                    menuLabel
                )
                {
                    method.Invoke(
                        component,
                        null
                    );

                    return true;
                }
            }
        }

        return false;
    }
}
