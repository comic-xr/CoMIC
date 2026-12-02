using System;
using System.Reflection;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

public class ContextLensTroubleshootingUIActions : MonoBehaviour
{
    // =========================================================
    // REFERENCES
    // =========================================================

    [Header("Core References")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;

    [SerializeField]
    private ContextLensAIBaselineController aiBaselineController;

    [SerializeField]
    private ContextLensTroubleshootingUI troubleshootingUI;


    // =========================================================
    // BUTTONS
    // =========================================================

    [Header("Main Troubleshooting Buttons")]
    [SerializeField]
    private Button doneButton;

    [SerializeField]
    private Button cannotTellButton;

    [SerializeField]
    private Button nextCheckButton;


    /*
     * This is the separate white button visible on the
     * Home Theater screen:
     *
     * SCAN RECEIVER DISPLAY
     *
     * If it is not assigned manually, this script will try
     * to find it by its visible button text.
     */
    [Header("Home Theater Camera Evidence")]
    [SerializeField]
    private Button receiverScanButton;


    // =========================================================
    // INTERACTION STATE
    // =========================================================

    [Header("Interaction State")]
    [SerializeField]
    private bool resultSelectionMode = false;

    [SerializeField]
    private bool completedStateApplied = false;

    [SerializeField]
    private string lastConfiguredCheckId = "";

    [SerializeField]
    private int lastConfiguredContextVersion = -1;

    [SerializeField]
    private string lastSessionId = "";

    [SerializeField]
    private int lastAutomaticRequestContextVersion = -1;


    private TroubleshootingSelectionResult pendingSelection;

    private bool actionAttemptRecorded = false;


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        FindReferences();
        ConnectButtons();

        RestoreNormalButtonLabels();
        HideReceiverScanButton();
    }


    private void Update()
    {
        if (troubleshootingController == null)
        {
            FindReferences();
        }


        if (troubleshootingController == null ||
            troubleshootingController.CurrentSession == null)
        {
            return;
        }


        /*
         * Detect a completely new troubleshooting session.
         */
        string currentSessionId =
            troubleshootingController
                .CurrentSession
                .sessionId ?? "";


        if (currentSessionId != lastSessionId)
        {
            lastSessionId =
                currentSessionId;

            lastConfiguredCheckId =
                "";

            lastConfiguredContextVersion =
                -1;

            lastAutomaticRequestContextVersion =
                -1;

            pendingSelection =
                null;

            actionAttemptRecorded =
                false;

            resultSelectionMode =
                false;

            completedStateApplied =
                false;
        }


        /*
         * Completed trial.
         */
        if (troubleshootingController.CurrentSession.isResolved)
        {
            if (!completedStateApplied)
            {
                ApplyCompletedState();
            }

            return;
        }


        /*
         * Home Theater uses the new participant-facing
         * one-step-at-a-time interaction.
         *
         * Epson preserves the previous interaction.
         */
        if (IsHomeTheaterSession())
        {
            RefreshHomeTheaterControls();

            return;
        }


        /*
         * Preserve previous Epson behavior.
         */
        if (completedStateApplied &&
            !resultSelectionMode)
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


        if (troubleshootingController == null)
        {
            troubleshootingController =
                FindFirstObjectByType<TroubleshootingController>();
        }


        if (experimentModeController == null)
        {
            experimentModeController =
                GetComponent<ContextLensExperimentModeController>();
        }


        if (experimentModeController == null)
        {
            experimentModeController =
                FindFirstObjectByType<ContextLensExperimentModeController>();
        }


        if (aiBaselineController == null)
        {
            aiBaselineController =
                GetComponent<ContextLensAIBaselineController>();
        }


        if (aiBaselineController == null)
        {
            aiBaselineController =
                FindFirstObjectByType<ContextLensAIBaselineController>();
        }


        if (troubleshootingUI == null)
        {
            troubleshootingUI =
                GetComponent<ContextLensTroubleshootingUI>();
        }


        if (troubleshootingUI == null)
        {
            troubleshootingUI =
                FindFirstObjectByType<ContextLensTroubleshootingUI>();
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


        if (receiverScanButton == null)
        {
            receiverScanButton =
                FindButtonByVisibleLabel(
                    "SCAN RECEIVER DISPLAY"
                );
        }
    }


    private Button FindButtonByVisibleLabel(
        string requiredText)
    {
        Button[] buttons =
            FindObjectsByType<Button>(
                FindObjectsInactive.Include,
                FindObjectsSortMode.None
            );


        foreach (Button button in buttons)
        {
            if (button == null)
            {
                continue;
            }


            TMP_Text label =
                button.GetComponentInChildren<TMP_Text>(
                    true
                );


            if (label == null)
            {
                continue;
            }


            if (string.Equals(
                    label.text.Trim(),
                    requiredText,
                    StringComparison.OrdinalIgnoreCase
                ))
            {
                return button;
            }
        }


        return null;
    }


    // =========================================================
    // BUTTON CONNECTIONS
    // =========================================================

    private void ConnectButtons()
    {
        if (doneButton != null)
        {
            doneButton.onClick.RemoveListener(
                HandleDonePressed
            );

            doneButton.onClick.AddListener(
                HandleDonePressed
            );
        }
        else
        {
            Debug.LogWarning(
                "ContextLens UI Actions: DoneButton was not found."
            );
        }


        if (cannotTellButton != null)
        {
            cannotTellButton.onClick.RemoveListener(
                HandleCannotTellPressed
            );

            cannotTellButton.onClick.AddListener(
                HandleCannotTellPressed
            );
        }
        else
        {
            Debug.LogWarning(
                "ContextLens UI Actions: CannotTellButton was not found."
            );
        }


        if (nextCheckButton != null)
        {
            nextCheckButton.onClick.RemoveListener(
                HandleNextCheckPressed
            );

            nextCheckButton.onClick.AddListener(
                HandleNextCheckPressed
            );
        }
        else
        {
            Debug.LogWarning(
                "ContextLens UI Actions: NextCheckButton was not found."
            );
        }
    }


    // =========================================================
    // SESSION TYPE
    // =========================================================

    private bool IsHomeTheaterSession()
    {
        if (troubleshootingController == null ||
            troubleshootingController.CurrentSession == null)
        {
            return false;
        }


        string deviceId =
            troubleshootingController
                .CurrentSession
                .selectedDeviceId ?? "";


        string deviceModel =
            troubleshootingController
                .CurrentSession
                .selectedDeviceModel ?? "";


        string normalizedId =
            deviceId.ToLowerInvariant();


        string normalizedModel =
            deviceModel.ToLowerInvariant();


        return
            normalizedId.Contains("home_theater") ||
            normalizedId.Contains("home-theater") ||
            normalizedModel.Contains("home theater") ||
            normalizedModel.Contains("av receiver") ||
            normalizedModel.Contains("arcam") ||
            normalizedModel.Contains("sony sxrd");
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
        completedStateApplied =
            true;

        resultSelectionMode =
            false;

        pendingSelection =
            null;

        actionAttemptRecorded =
            false;


        HideReceiverScanButton();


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


        SetButtonInteractable(
            doneButton,
            false
        );

        SetButtonInteractable(
            cannotTellButton,
            false
        );

        SetButtonInteractable(
            nextCheckButton,
            false
        );


        Debug.Log(
            "ContextLens UI Actions: " +
            "Session completed. Troubleshooting controls disabled."
        );
    }


    // =========================================================
    // CURRENT EXPERIMENT SELECTION
    // =========================================================

    private TroubleshootingSelectionResult
        GetCurrentSelection()
    {
        if (experimentModeController == null)
        {
            FindReferences();
        }


        /*
         * Condition A gets the accepted backend AI
         * decision directly.
         */
        if (experimentModeController != null &&
            experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline)
        {
            if (aiBaselineController != null &&
                aiBaselineController.LatestSelection != null)
            {
                return
                    aiBaselineController.LatestSelection;
            }


            return null;
        }


        /*
         * Conditions B and C use the experiment-mode
         * controller's accepted decision.
         */
        if (experimentModeController != null &&
            experimentModeController.LatestSelection != null)
        {
            return
                experimentModeController.LatestSelection;
        }


        return null;
    }


    // =========================================================
    // HOME THEATER AUTOMATIC FLOW
    // =========================================================

    private void RefreshHomeTheaterControls()
    {
        FindReferences();


        /*
         * Condition A can take a moment because a backend
         * network request is running.
         *
         * Do not allow the participant to press anything
         * during that period.
         */
        if (experimentModeController != null &&
            experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline &&
            aiBaselineController != null &&
            aiBaselineController.RequestInProgress)
        {
            ApplyWaitingForDecisionState();

            return;
        }


        TroubleshootingSelectionResult selection =
            GetCurrentSelection();


        /*
         * No selected step yet.
         *
         * Automatically request exactly one next-step decision.
         */
        if (selection == null ||
            string.IsNullOrWhiteSpace(
                selection.selectedCheckId
            ))
        {
            ApplyWaitingForDecisionState();

            RequestNextHomeTheaterStepIfNeeded();

            return;
        }


        int currentContextVersion =
            troubleshootingController
                .CurrentSession
                .contextVersion;


        /*
         * Only rebuild button labels when the selected
         * step or state version changes.
         */
        if (selection.selectedCheckId ==
                lastConfiguredCheckId &&
            currentContextVersion ==
                lastConfiguredContextVersion)
        {
            return;
        }


        ConfigureHomeTheaterSelection(
            selection
        );
    }


    private void RequestNextHomeTheaterStepIfNeeded()
    {
        if (experimentModeController == null ||
            troubleshootingController == null ||
            troubleshootingController.CurrentSession == null)
        {
            return;
        }


        int currentContextVersion =
            troubleshootingController
                .CurrentSession
                .contextVersion;


        /*
         * Prevent Update() from firing the same selection
         * request every frame.
         */
        if (lastAutomaticRequestContextVersion ==
            currentContextVersion)
        {
            return;
        }


        /*
         * Condition A already has a network request running.
         */
        if (experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline &&
            aiBaselineController != null &&
            aiBaselineController.RequestInProgress)
        {
            return;
        }


        lastAutomaticRequestContextVersion =
            currentContextVersion;


        Debug.Log(
            "ContextLens Mobile Flow: " +
            "Automatically requesting the next Home Theater step."
        );


        experimentModeController
            .SelectNextStep();
    }


    private void RequestNextHomeTheaterStepNow()
    {
        if (experimentModeController == null)
        {
            FindReferences();
        }


        if (experimentModeController == null)
        {
            Debug.LogError(
                "ContextLens Mobile Flow: " +
                "Experiment Mode Controller was not found."
            );

            return;
        }


        if (troubleshootingController == null ||
            troubleshootingController.CurrentSession == null)
        {
            return;
        }


        lastConfiguredCheckId =
            "";

        lastConfiguredContextVersion =
            -1;


        lastAutomaticRequestContextVersion =
            troubleshootingController
                .CurrentSession
                .contextVersion;


        ApplyWaitingForDecisionState();


        experimentModeController
            .SelectNextStep();
    }


    private void ApplyWaitingForDecisionState()
    {
        HideReceiverScanButton();


        SetButtonLabel(
            doneButton,
            "Waiting for next check..."
        );

        SetButtonLabel(
            cannotTellButton,
            "Please wait"
        );

        SetButtonLabel(
            nextCheckButton,
            "Please wait"
        );


        SetButtonInteractable(
            doneButton,
            false
        );

        SetButtonInteractable(
            cannotTellButton,
            false
        );

        SetButtonInteractable(
            nextCheckButton,
            false
        );
    }


    private void ConfigureHomeTheaterSelection(
        TroubleshootingSelectionResult selection)
    {
        if (selection == null)
        {
            return;
        }


        string checkId =
            selection.selectedCheckId;


        lastConfiguredCheckId =
            checkId;


        lastConfiguredContextVersion =
            troubleshootingController
                .CurrentSession
                .contextVersion;


        lastAutomaticRequestContextVersion =
            -1;


        pendingSelection =
            null;

        actionAttemptRecorded =
            false;

        resultSelectionMode =
            false;


        HideReceiverScanButton();


        /*
         * Default:
         *
         * Home Theater always treats the 3 main buttons as:
         *
         * Result 1
         * Result 2
         * Not sure
         *
         * The user does NOT press "I checked it" and then
         * choose another result.
         */
        SetButtonInteractable(
            doneButton,
            true
        );

        SetButtonInteractable(
            cannotTellButton,
            true
        );

        SetButtonInteractable(
            nextCheckButton,
            true
        );


        switch (checkId)
        {
            // =================================================
            // AUDIO INPUT FORMAT
            // =================================================

            case "ht_check_incoming_audio_format":

                /*
                 * This check must come from the receiver
                 * display camera evidence.
                 *
                 * Disable the generic result buttons so
                 * another state cannot accidentally be recorded.
                 */
                SetButtonLabel(
                    doneButton,
                    "Use receiver scan below"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Use receiver scan below"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Use receiver scan below"
                );


                SetButtonInteractable(
                    doneButton,
                    false
                );

                SetButtonInteractable(
                    cannotTellButton,
                    false
                );

                SetButtonInteractable(
                    nextCheckButton,
                    false
                );


                ShowReceiverScanButton();

                break;


            // =================================================
            // RESTORE MULTICHANNEL SOURCE
            // =================================================

            case "ht_action_restore_multichannel_source":

                SetButtonLabel(
                    doneButton,
                    "Multichannel restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still stereo / 2-channel"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // PICTURE CHECK
            // =================================================

            case "ht_check_projected_image_geometry":

                SetButtonLabel(
                    doneButton,
                    "Picture size is correct"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Picture is too small"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // PICTURE CORRECTION
            // =================================================

            case "ht_action_restore_picture_geometry":

                SetButtonLabel(
                    doneButton,
                    "Picture restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still too small"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // LISTENING MODE CHECK
            // =================================================

            case "ht_check_listening_mode":

                SetButtonLabel(
                    doneButton,
                    "Listening mode is correct"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Listening mode is wrong"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // LISTENING MODE CORRECTION
            // =================================================

            case "ht_action_set_multichannel_mode":

                SetButtonLabel(
                    doneButton,
                    "Surround mode restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still wrong"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // SPEAKER TEST
            // =================================================

            case "ht_check_internal_speaker_test":

                SetButtonLabel(
                    doneButton,
                    "Speaker test passes"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Speaker test fails"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // SPEAKER CORRECTION
            // =================================================

            case "ht_action_restore_speaker_configuration":

                SetButtonLabel(
                    doneButton,
                    "Speakers restored"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still failing"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            // =================================================
            // FINAL HOME THEATER VERIFICATION
            // =================================================

            case "ht_verify_original_goal":

                SetButtonLabel(
                    doneButton,
                    "Yes - picture + surround work"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "No - problem remains"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;


            default:

                Debug.LogWarning(
                    "ContextLens Mobile Flow: " +
                    "Unknown Home Theater step: " +
                    checkId
                );


                SetButtonLabel(
                    doneButton,
                    "Observed / successful"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Problem still present"
                );

                SetButtonLabel(
                    nextCheckButton,
                    "Not sure"
                );

                break;
        }


        Debug.Log(
            "ContextLens Mobile Flow: " +
            "Configured buttons for " +
            checkId
        );
    }


    // =========================================================
    // DONE / PRIMARY RESULT
    // =========================================================

    public void HandleDonePressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();

            return;
        }


        /*
         * Home Theater:
         *
         * The button is already the actual result.
         * There is no extra "I checked it" stage.
         */
        if (IsHomeTheaterSession())
        {
            pendingSelection =
                GetCurrentSelection();


            if (!EnsurePendingSelection())
            {
                return;
            }


            if (IsCorrectiveAction(
                    pendingSelection.selectedCheckId
                ))
            {
                RecordActionAttemptIfNeeded();
            }


            RecordPrimaryResult();

            return;
        }


        // =====================================================
        // LEGACY EPSON BEHAVIOR
        // =====================================================

        if (resultSelectionMode)
        {
            RecordPrimaryResult();

            return;
        }


        TroubleshootingSelectionResult selection =
            GetCurrentSelection();


        if (selection == null ||
            string.IsNullOrWhiteSpace(
                selection.selectedCheckId
            ))
        {
            Debug.LogWarning(
                "ContextLens UI Actions: " +
                "There is no active troubleshooting check."
            );

            return;
        }


        pendingSelection =
            selection;


        if (IsCorrectiveAction(
                pendingSelection.selectedCheckId
            ))
        {
            RecordActionAttemptIfNeeded();
        }


        EnterResultSelectionMode();
    }


    // =========================================================
    // SECONDARY RESULT
    // =========================================================

    public void HandleCannotTellPressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();

            return;
        }


        /*
         * Home Theater:
         *
         * Middle button is directly Result #2.
         */
        if (IsHomeTheaterSession())
        {
            pendingSelection =
                GetCurrentSelection();


            if (!EnsurePendingSelection())
            {
                return;
            }


            if (IsCorrectiveAction(
                    pendingSelection.selectedCheckId
                ))
            {
                RecordActionAttemptIfNeeded();
            }


            RecordSecondaryResult();

            return;
        }


        // =====================================================
        // LEGACY EPSON
        // =====================================================

        if (resultSelectionMode)
        {
            RecordSecondaryResult();

            return;
        }


        pendingSelection =
            GetCurrentSelection();


        if (pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            ))
        {
            Debug.LogWarning(
                "ContextLens UI Actions: " +
                "There is no active troubleshooting check."
            );

            return;
        }


        if (IsCorrectiveAction(
                pendingSelection.selectedCheckId
            ))
        {
            RecordActionAttemptIfNeeded();
        }


        RecordUncertainResult();
    }


    // =========================================================
    // THIRD BUTTON
    // =========================================================

    public void HandleNextCheckPressed()
    {
        if (IsSessionResolved())
        {
            ApplyCompletedState();

            return;
        }


        /*
         * IMPORTANT:
         *
         * In the Home Theater experiment this is NEVER a
         * manual "skip to another check" command.
         *
         * It is only the third result:
         *
         * Not sure
         */
        if (IsHomeTheaterSession())
        {
            pendingSelection =
                GetCurrentSelection();


            if (!EnsurePendingSelection())
            {
                return;
            }


            if (IsCorrectiveAction(
                    pendingSelection.selectedCheckId
                ))
            {
                RecordActionAttemptIfNeeded();
            }


            RecordUncertainResult();

            return;
        }


        // =====================================================
        // LEGACY EPSON
        // =====================================================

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
            Debug.LogError(
                "ContextLens UI Actions: " +
                "Experiment Mode Controller was not found."
            );

            return;
        }


        bool invoked =
            InvokeContextMenuCommand(
                experimentModeController,
                "DEV - Select Next Step Using Active Condition"
            );


        if (!invoked)
        {
            Debug.LogError(
                "ContextLens UI Actions: Could not find " +
                "'DEV - Select Next Step Using Active Condition'."
            );

            return;
        }


        Debug.Log(
            "ContextLens UI Actions: " +
            "Next Check button requested a new experiment decision."
        );
    }


    // =========================================================
    // LEGACY EPSON RESULT-SELECTION MODE
    // =========================================================

    private void EnterResultSelectionMode()
    {
        if (pendingSelection == null)
        {
            return;
        }


        resultSelectionMode =
            true;


        string checkId =
            pendingSelection.selectedCheckId;


        switch (checkId)
        {
            case "check_print_destination":

                SetButtonLabel(
                    doneButton,
                    "Epson is selected"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Different destination"
                );

                break;


            case "check_paper_availability":

                SetButtonLabel(
                    doneButton,
                    "Paper is available"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Paper is missing"
                );

                break;


            case "check_printer_status":

                SetButtonLabel(
                    doneButton,
                    "Status looks ready"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Problem / warning shown"
                );

                break;


            case "action_select_epson_destination":

                SetButtonLabel(
                    doneButton,
                    "Epson is now selected"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still wrong destination"
                );

                break;


            case "action_load_paper":

                SetButtonLabel(
                    doneButton,
                    "Paper is now loaded"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "Still no paper"
                );

                break;


            case "verify_current_printed_output":

                SetButtonLabel(
                    doneButton,
                    "Current token printed"
                );

                SetButtonLabel(
                    cannotTellButton,
                    "No / wrong output"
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
        completedStateApplied =
            false;

        resultSelectionMode =
            false;


        HideReceiverScanButton();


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


        SetButtonInteractable(
            doneButton,
            true
        );

        SetButtonInteractable(
            cannotTellButton,
            true
        );

        SetButtonInteractable(
            nextCheckButton,
            true
        );
    }


    // =========================================================
    // PRIMARY RESULT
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
            // =================================================
            // HOME THEATER
            // =================================================

            case "ht_action_restore_multichannel_source":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_restore_multichannel_source",
                    ActionResultStatus.Success,
                    evidence,
                    "source_not_multichannel",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "receiver_incoming_audio_format",
                    "Dolby Digital 5.1",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_projected_image_geometry":

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "correct_size_and_geometry",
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
                    "ht_action_restore_picture_geometry",
                    ActionResultStatus.Success,
                    evidence,
                    "picture_sizing_mismatch",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "restored_correct_size",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_listening_mode":

                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "correct_multichannel_mode",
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
                    "ht_action_set_multichannel_mode",
                    ActionResultStatus.Success,
                    evidence,
                    "listening_mode_mismatch",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "multichannel_mode_restored",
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
                    "ht_action_restore_speaker_configuration",
                    ActionResultStatus.Success,
                    evidence,
                    "speaker_path_issue",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "pass_after_configuration_restore",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_verify_original_goal":

                troubleshootingController.RecordObservation(
                    "home_theater_final_verification",
                    "full_size_video_and_multichannel_surround_working",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.RecordGoalVerification(
                    true,
                    evidence,
                    "Full-size projected video and multichannel surround audio are working."
                );

                break;


            // =================================================
            // EPSON
            // =================================================

            case "check_print_destination":

                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "true",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.SetConditionPresence(
                    "wrong_destination",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "check_paper_availability":

                troubleshootingController.RecordObservation(
                    "paper_available",
                    "true",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.SetConditionPresence(
                    "paper_missing",
                    ConditionPresence.Absent,
                    evidence
                );

                break;


            case "check_printer_status":

                troubleshootingController.RecordObservation(
                    "printer_status",
                    "ready",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "action_select_epson_destination":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "select_epson_destination",
                    ActionResultStatus.Success,
                    evidence,
                    "wrong_destination",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "true",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "action_load_paper":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "load_paper",
                    ActionResultStatus.Success,
                    evidence,
                    "paper_missing",
                    ConditionPresence.Absent
                );


                troubleshootingController.RecordObservation(
                    "paper_available",
                    "true",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "verify_current_printed_output":

                if (troubleshootingController.CurrentSession != null)
                {
                    troubleshootingController
                        .RecordFunctionalVerification(
                            troubleshootingController
                                .CurrentSession
                                .verificationToken,
                            evidence
                        );
                }

                break;


            default:

                Debug.LogWarning(
                    "ContextLens UI Actions: " +
                    "No primary-result mapping exists for " +
                    checkId
                );

                break;
        }


        FinishResultRecording();
    }


    // =========================================================
    // SECONDARY RESULT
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
            // =================================================
            // HOME THEATER
            // =================================================

            case "ht_action_restore_multichannel_source":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_restore_multichannel_source",
                    ActionResultStatus.Failure,
                    evidence,
                    "source_not_multichannel",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "receiver_incoming_audio_format",
                    "Stereo / 2-channel",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_projected_image_geometry":

                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "too_small_or_incorrect",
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
                    "ht_action_restore_picture_geometry",
                    ActionResultStatus.Failure,
                    evidence,
                    "picture_sizing_mismatch",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "projected_image_geometry",
                    "still_too_small",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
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
                    "ht_action_set_multichannel_mode",
                    ActionResultStatus.Failure,
                    evidence,
                    "listening_mode_mismatch",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "receiver_listening_mode",
                    "still_mismatched",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_check_internal_speaker_test":

                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "failure",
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
                    "ht_action_restore_speaker_configuration",
                    ActionResultStatus.Failure,
                    evidence,
                    "speaker_path_issue",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "internal_speaker_test",
                    "still_failing",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "ht_verify_original_goal":

                troubleshootingController.RecordObservation(
                    "home_theater_final_verification",
                    "goal_not_restored",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.RecordGoalVerification(
                    false,
                    evidence,
                    "The original Home Theater goal is not yet restored."
                );

                break;


            // =================================================
            // EPSON
            // =================================================

            case "check_print_destination":

                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "false",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.SetConditionPresence(
                    "wrong_destination",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "check_paper_availability":

                troubleshootingController.RecordObservation(
                    "paper_available",
                    "false",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );


                troubleshootingController.SetConditionPresence(
                    "paper_missing",
                    ConditionPresence.Present,
                    evidence
                );

                break;


            case "check_printer_status":

                troubleshootingController.RecordObservation(
                    "printer_status",
                    "problem_reported",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "action_select_epson_destination":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "select_epson_destination",
                    ActionResultStatus.Failure,
                    evidence,
                    "wrong_destination",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "false",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "action_load_paper":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "load_paper",
                    ActionResultStatus.Failure,
                    evidence,
                    "paper_missing",
                    ConditionPresence.Present
                );


                troubleshootingController.RecordObservation(
                    "paper_available",
                    "false",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Current
                );

                break;


            case "verify_current_printed_output":

                troubleshootingController.RecordFunctionalVerification(
                    "NO_CURRENT_TRIAL_OUTPUT",
                    evidence
                );

                break;


            default:

                Debug.LogWarning(
                    "ContextLens UI Actions: " +
                    "No secondary-result mapping exists for " +
                    checkId
                );

                break;
        }


        FinishResultRecording();
    }


    // =========================================================
    // UNCERTAIN RESULT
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
            // =================================================
            // HOME THEATER
            // =================================================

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


            case "ht_action_restore_multichannel_source":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_restore_multichannel_source",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "source_not_multichannel",
                    ConditionPresence.Unknown
                );

                break;


            case "ht_action_restore_picture_geometry":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_restore_picture_geometry",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "picture_sizing_mismatch",
                    ConditionPresence.Unknown
                );

                break;


            case "ht_action_set_multichannel_mode":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_set_multichannel_mode",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "listening_mode_mismatch",
                    ConditionPresence.Unknown
                );

                break;


            case "ht_action_restore_speaker_configuration":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "ht_action_restore_speaker_configuration",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "speaker_path_issue",
                    ConditionPresence.Unknown
                );

                break;


            case "ht_verify_original_goal":

                troubleshootingController.RecordObservation(
                    "home_theater_final_verification",
                    "uncertain",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                break;


            // =================================================
            // EPSON
            // =================================================

            case "check_print_destination":

                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );


                troubleshootingController.SetConditionPresence(
                    "wrong_destination",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            case "check_paper_availability":

                troubleshootingController.RecordObservation(
                    "paper_available",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );


                troubleshootingController.SetConditionPresence(
                    "paper_missing",
                    ConditionPresence.Unknown,
                    evidence
                );

                break;


            case "check_printer_status":

                troubleshootingController.RecordObservation(
                    "printer_status",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                break;


            case "action_select_epson_destination":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "select_epson_destination",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "wrong_destination",
                    ConditionPresence.Unknown
                );


                troubleshootingController.RecordObservation(
                    "print_destination_is_epson",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                break;


            case "action_load_paper":

                RecordActionAttemptIfNeeded();


                troubleshootingController.RecordActionResult(
                    "load_paper",
                    ActionResultStatus.Uncertain,
                    evidence,
                    "paper_missing",
                    ConditionPresence.Unknown
                );


                troubleshootingController.RecordObservation(
                    "paper_available",
                    "unknown",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
                );

                break;


            case "verify_current_printed_output":

                troubleshootingController.RecordObservation(
                    "current_print_verification",
                    "uncertain",
                    EvidenceSourceType.User,
                    evidence,
                    ObservationValidity.Unknown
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
    // ACTION ATTEMPT RECORDING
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


        switch (checkId)
        {
            case "ht_action_restore_multichannel_source":

                troubleshootingController.RecordActionAttempt(
                    "ht_action_restore_multichannel_source",
                    "Restore multichannel output from the source"
                );

                actionAttemptRecorded =
                    true;

                break;


            case "ht_action_restore_picture_geometry":

                troubleshootingController.RecordActionAttempt(
                    "ht_action_restore_picture_geometry",
                    "Restore projected picture size and geometry"
                );

                actionAttemptRecorded =
                    true;

                break;


            case "ht_action_set_multichannel_mode":

                troubleshootingController.RecordActionAttempt(
                    "ht_action_set_multichannel_mode",
                    "Set the receiver to the correct multichannel listening mode"
                );

                actionAttemptRecorded =
                    true;

                break;


            case "ht_action_restore_speaker_configuration":

                troubleshootingController.RecordActionAttempt(
                    "ht_action_restore_speaker_configuration",
                    "Restore the receiver speaker configuration"
                );

                actionAttemptRecorded =
                    true;

                break;


            case "action_select_epson_destination":

                troubleshootingController.RecordActionAttempt(
                    "select_epson_destination",
                    "Select Epson ET-3850 as the print destination"
                );

                actionAttemptRecorded =
                    true;

                break;


            case "action_load_paper":

                troubleshootingController.RecordActionAttempt(
                    "load_paper",
                    "Load paper into the Epson cassette"
                );

                actionAttemptRecorded =
                    true;

                break;
        }
    }


    private bool IsCorrectiveAction(
        string checkId)
    {
        return
            checkId ==
                "ht_action_restore_multichannel_source" ||

            checkId ==
                "ht_action_restore_picture_geometry" ||

            checkId ==
                "ht_action_set_multichannel_mode" ||

            checkId ==
                "ht_action_restore_speaker_configuration" ||

            checkId ==
                "action_select_epson_destination" ||

            checkId ==
                "action_load_paper";
    }


    // =========================================================
    // FINISH RESULT
    // =========================================================

    private void FinishResultRecording()
    {
        string completedCheckId =
            pendingSelection != null
                ? pendingSelection.selectedCheckId
                : "";


        if (!string.IsNullOrWhiteSpace(
                completedCheckId
            ))
        {
            Debug.Log(
                "ContextLens UI Actions: Result recorded for " +
                completedCheckId
            );
        }


        pendingSelection =
            null;

        actionAttemptRecorded =
            false;

        resultSelectionMode =
            false;


        if (troubleshootingUI != null)
        {
            troubleshootingUI
                .DevRefreshTroubleshootingUI();
        }


        /*
         * Successful final verification.
         */
        if (IsSessionResolved())
        {
            ApplyCompletedState();


            Debug.Log(
                "ContextLens UI Actions: " +
                "Original troubleshooting goal verified. " +
                "Session is complete."
            );


            return;
        }


        /*
         * HOME THEATER:
         *
         * Do NOT make the participant press Next Check.
         *
         * A fresh selection is requested automatically
         * after exactly one result has been recorded.
         */
        if (IsHomeTheaterSession())
        {
            RequestNextHomeTheaterStepNow();


            Debug.Log(
                "ContextLens Mobile Flow: " +
                "Result recorded. Automatically selecting the next step."
            );


            return;
        }


        /*
         * Epson keeps its original interaction.
         */
        RestoreNormalButtonLabels();


        Debug.Log(
            "ContextLens UI Actions: " +
            "Troubleshooting state updated. " +
            "Press Next check to continue."
        );
    }


    private bool EnsurePendingSelection()
    {
        if (troubleshootingController == null)
        {
            FindReferences();
        }


        if (troubleshootingController == null)
        {
            Debug.LogError(
                "ContextLens UI Actions: " +
                "TroubleshootingController was not found."
            );

            return false;
        }


        if (pendingSelection == null)
        {
            pendingSelection =
                GetCurrentSelection();
        }


        if (pendingSelection == null ||
            string.IsNullOrWhiteSpace(
                pendingSelection.selectedCheckId
            ))
        {
            Debug.LogWarning(
                "ContextLens UI Actions: " +
                "No troubleshooting selection is available."
            );

            return false;
        }


        return true;
    }


    // =========================================================
    // RECEIVER SCAN BUTTON
    // =========================================================

    private void ShowReceiverScanButton()
    {
        if (receiverScanButton == null)
        {
            receiverScanButton =
                FindButtonByVisibleLabel(
                    "SCAN RECEIVER DISPLAY"
                );
        }


        if (receiverScanButton == null)
        {
            Debug.LogWarning(
                "ContextLens Mobile Flow: " +
                "SCAN RECEIVER DISPLAY button was not found."
            );

            return;
        }


        receiverScanButton
            .gameObject
            .SetActive(
                true
            );


        receiverScanButton.interactable =
            true;
    }


    private void HideReceiverScanButton()
    {
        if (receiverScanButton == null)
        {
            receiverScanButton =
                FindButtonByVisibleLabel(
                    "SCAN RECEIVER DISPLAY"
                );
        }


        if (receiverScanButton == null)
        {
            return;
        }


        receiverScanButton.interactable =
            false;


        receiverScanButton
            .gameObject
            .SetActive(
                false
            );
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
            button.GetComponentInChildren<TMP_Text>(
                true
            );


        if (text != null)
        {
            text.text =
                label;
        }
    }


    private void SetButtonInteractable(
        Button button,
        bool interactable)
    {
        if (button == null)
        {
            return;
        }


        button.interactable =
            interactable;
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


    // =========================================================
    // LEGACY CONTEXT-MENU INVOCATION
    // =========================================================

    private bool InvokeContextMenuCommand(
        MonoBehaviour component,
        string menuLabel
    )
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


        foreach (MethodInfo method in methods)
        {
            object[] attributes =
                method.GetCustomAttributes(
                    typeof(ContextMenu),
                    true
                );


            foreach (object attributeObject in attributes)
            {
                ContextMenu contextMenu =
                    attributeObject as ContextMenu;


                if (contextMenu == null)
                {
                    continue;
                }


                if (contextMenu.menuItem ==
                    menuLabel)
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