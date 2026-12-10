using TMPro;
using UnityEngine;

public class ContextLensTroubleshootingUI : MonoBehaviour
{
    // =========================================================
    // CORE COMPONENTS
    // =========================================================

    [Header("Core ContextLens Components")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private ContextLensKnowledgeRouter knowledgeRouter;

    [SerializeField]
    private EpsonTroubleshootingCatalogue epsonCatalogue;

    [SerializeField]
    private HomeTheaterTroubleshootingCatalogue homeTheaterCatalogue;

    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;

    [SerializeField]
    private ContextLensAIBaselineController aiBaselineController;


    // =========================================================
    // HEADER UI
    // =========================================================

    [Header("Header UI")]
    [SerializeField]
    private TMP_Text headerTitleText;

    [SerializeField]
    private TMP_Text connectionStatusText;

    [SerializeField]
    private TMP_Text headerSubtitleText;


    // =========================================================
    // DEVICE UI
    // =========================================================

    [Header("Device UI")]
    [SerializeField]
    private TMP_Text deviceNameText;

    [SerializeField]
    private TMP_Text deviceSubtitleText;

    [SerializeField]
    private TMP_Text deviceVerifiedText;


    // =========================================================
    // VISUAL CONTEXT UI
    // =========================================================

    [Header("Visual Context UI")]
    [SerializeField]
    private TMP_Text visualContextLabel;


    // =========================================================
    // TROUBLESHOOTING UI
    // =========================================================

    [Header("Troubleshooting UI")]
    [SerializeField]
    private TMP_Text currentStepText;

    [SerializeField]
    private TMP_Text whyText;

    [SerializeField]
    private TMP_Text sourceText;

    [SerializeField]
    private TMP_Text statusText;


    // =========================================================
    // PROGRESS UI
    // =========================================================

    [Header("Progress UI")]
    [SerializeField]
    private TMP_Text progressTitleText;

    [SerializeField]
    private TMP_Text progressSummaryText;


    // =========================================================
    // VERIFICATION UI
    // =========================================================

    [Header("Verification UI")]
    [SerializeField]
    private TMP_Text verificationTitleText;

    [SerializeField]
    private TMP_Text verificationBodyText;


    // =========================================================
    // SESSION FOOTER UI
    // =========================================================

    [Header("Session Footer UI")]
    [SerializeField]
    private TMP_Text evidenceTitleText;

    [SerializeField]
    private TMP_Text evidenceSummaryText;


    // =========================================================
    // REFRESH
    // =========================================================

    [Header("Refresh")]
    [SerializeField]
    private float refreshIntervalSeconds = 0.25f;

    private float nextRefreshTime;


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        FindCoreComponents();
        FindUIReferences();
        RefreshUI();
    }


    private void Start()
    {
        RefreshUI();
    }


    private void Update()
    {
        if (Time.unscaledTime < nextRefreshTime)
        {
            return;
        }

        nextRefreshTime =
            Time.unscaledTime + refreshIntervalSeconds;

        RefreshUI();
    }


    // =========================================================
    // REFERENCES
    // =========================================================

    private void FindCoreComponents()
    {
        if (troubleshootingController == null)
        {
            troubleshootingController =
                GetComponent<TroubleshootingController>();
        }

        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                GetComponent<ContextLensKnowledgeRouter>();
        }

        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                FindFirstObjectByType<ContextLensKnowledgeRouter>();
        }

        if (epsonCatalogue == null)
        {
            epsonCatalogue =
                GetComponent<EpsonTroubleshootingCatalogue>();
        }

        if (homeTheaterCatalogue == null)
        {
            homeTheaterCatalogue =
                GetComponent<HomeTheaterTroubleshootingCatalogue>();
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
    }


    private void FindUIReferences()
    {
        headerTitleText =
            FindTextIfMissing(
                headerTitleText,
                "HeaderTitleText"
            );

        connectionStatusText =
            FindTextIfMissing(
                connectionStatusText,
                "ConnectionStatusText"
            );

        headerSubtitleText =
            FindTextIfMissing(
                headerSubtitleText,
                "HeaderSubtitleText"
            );

        deviceNameText =
            FindTextIfMissing(
                deviceNameText,
                "DeviceNameText"
            );

        deviceSubtitleText =
            FindTextIfMissing(
                deviceSubtitleText,
                "DeviceSubtitleText"
            );

        deviceVerifiedText =
            FindTextIfMissing(
                deviceVerifiedText,
                "DeviceVerifiedText"
            );

        visualContextLabel =
            FindTextIfMissing(
                visualContextLabel,
                "VisualContextLabel"
            );

        currentStepText =
            FindTextIfMissing(
                currentStepText,
                "CurrentStepText"
            );

        whyText =
            FindTextIfMissing(
                whyText,
                "WhyText"
            );

        sourceText =
            FindTextIfMissing(
                sourceText,
                "SourceText"
            );

        statusText =
            FindTextIfMissing(
                statusText,
                "StatusText"
            );

        progressTitleText =
            FindTextIfMissing(
                progressTitleText,
                "ProgressTitleText"
            );

        progressSummaryText =
            FindTextIfMissing(
                progressSummaryText,
                "ProgressSummaryText"
            );

        verificationTitleText =
            FindTextIfMissing(
                verificationTitleText,
                "VerificationTitleText"
            );

        verificationBodyText =
            FindTextIfMissing(
                verificationBodyText,
                "VerificationBodyText"
            );

        evidenceTitleText =
            FindTextIfMissing(
                evidenceTitleText,
                "EvidenceTitleText"
            );

        evidenceSummaryText =
            FindTextIfMissing(
                evidenceSummaryText,
                "EvidenceSummaryText"
            );
    }


    private TMP_Text FindTextIfMissing(
        TMP_Text currentReference,
        string objectName
    )
    {
        if (currentReference != null)
        {
            return currentReference;
        }

        GameObject targetObject =
            GameObject.Find(objectName);

        if (targetObject == null)
        {
            return null;
        }

        return targetObject.GetComponent<TMP_Text>();
    }


    // =========================================================
    // MAIN REFRESH
    // =========================================================

    public void RefreshUI()
    {
        FindCoreComponents();
        FindUIReferences();

        UpdateHeader();

        if (troubleshootingController == null)
        {
            ShowNoSessionState(
                "Troubleshooting controller unavailable."
            );

            return;
        }

        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;

        if (session == null)
        {
            ShowNoSessionState(
                "Waiting for troubleshooting session..."
            );

            return;
        }

        TroubleshootingSelectionResult selection =
            GetSelectionForActiveCondition();

        UpdateDeviceCard(session);
        UpdateVisualContext(session, selection);
        UpdateProgressPanel(session, selection);
        UpdateVerificationCard(session);
        UpdateSessionFooter(session);

        if (session.isResolved)
        {
            ShowCompletedState(session);
            return;
        }

        UpdateCurrentCheckCard(
            session,
            selection
        );
    }


    // =========================================================
    // EXPERIMENT CONDITION SELECTION
    // =========================================================

    private TroubleshootingSelectionResult
        GetSelectionForActiveCondition()
    {
        if (experimentModeController == null)
        {
            return null;
        }

        if (
            experimentModeController.ActiveCondition ==
            ContextLensExperimentCondition.A_AI_Baseline
        )
        {
            return GetConditionASelection();
        }

        return experimentModeController.LatestSelection;
    }


    private TroubleshootingSelectionResult
        GetConditionASelection()
    {
        if (aiBaselineController == null)
        {
            return null;
        }

        ContextLensAIBaselineResponse response =
            aiBaselineController.LatestResponse;

        if (
            response == null ||
            !response.success
        )
        {
            return null;
        }

        TroubleshootingSelectionResult selection =
            new TroubleshootingSelectionResult();

        selection.selectedCheckId =
            response.selectedCheckId;

        selection.selectedDisplayName =
            response.selectedDisplayName;

        selection.selectionReason =
            response.reasoning;

        selection.contextVersion =
            response.contextVersion;

        selection.selectedScore =
            0f;

        return selection;
    }


    // =========================================================
    // HEADER
    // =========================================================

    private void UpdateHeader()
    {
        if (headerTitleText != null)
        {
            headerTitleText.text =
                "ContextLens";
        }

        if (connectionStatusText != null)
        {
            connectionStatusText.text =
                "● CONNECTED";
        }

        if (headerSubtitleText != null)
        {
            headerSubtitleText.text =
                "Evidence-guided troubleshooting";
        }
    }


    // =========================================================
    // DEVICE CARD
    // =========================================================

    private void UpdateDeviceCard(
        TroubleshootingSessionState session
    )
    {
        if (session == null)
        {
            return;
        }

        if (deviceNameText != null)
        {
            deviceNameText.text =
                session.selectedDeviceModel;
        }

        if (deviceSubtitleText != null)
        {
            deviceSubtitleText.text =
                session.activeTask;
        }

        if (deviceVerifiedText != null)
        {
            bool hasValidDevice =
                !string.IsNullOrWhiteSpace(
                    session.selectedDeviceModel
                );

            deviceVerifiedText.text =
                hasValidDevice
                    ? "● Identified"
                    : "";
        }
    }


    // =========================================================
    // VISUAL CONTEXT
    // =========================================================

    private void UpdateVisualContext(
        TroubleshootingSessionState session,
        TroubleshootingSelectionResult selection
    )
    {
        if (visualContextLabel == null)
        {
            return;
        }

        if (!IsHomeTheaterSession(session))
        {
            visualContextLabel.text =
                "DEVICE CONTEXT";

            return;
        }

        string checkId =
            selection == null
                ? ""
                : selection.selectedCheckId;

        if (checkId.Contains("picture"))
        {
            visualContextLabel.text =
                "PROJECTED PICTURE";
        }
        else if (
            checkId.Contains("listening_mode")
        )
        {
            visualContextLabel.text =
                "RECEIVER LISTENING MODE";
        }
        else if (
            checkId.Contains("speaker")
        )
        {
            visualContextLabel.text =
                "SPEAKER PATH";
        }
        else if (
            checkId.Contains("verify")
        )
        {
            visualContextLabel.text =
                "FINAL VERIFICATION";
        }
        else if (
            checkId.Contains("audio") ||
            checkId.Contains("multichannel")
        )
        {
            visualContextLabel.text =
                "RECEIVER AUDIO";
        }
        else
        {
            visualContextLabel.text =
                "HOME THEATER CONTEXT";
        }
    }


    // =========================================================
    // CURRENT STEP
    // =========================================================

    private void UpdateCurrentCheckCard(
        TroubleshootingSessionState session,
        TroubleshootingSelectionResult selection
    )
    {
        if (
            selection == null ||
            string.IsNullOrWhiteSpace(
                selection.selectedCheckId
            )
        )
        {
            ShowWaitingForSelection(session);
            return;
        }

        string checkId =
            selection.selectedCheckId;

        if (currentStepText != null)
        {
            currentStepText.text =
                "CURRENT STEP\n" +
                GetShortStepName(
                    checkId,
                    selection.selectedDisplayName
                );
        }

        if (whyText != null)
        {
            whyText.text =
                "WHY THIS STEP?\n" +
                GetWhyText(checkId);
        }

        UpdateSourceText(
            session,
            checkId
        );

        UpdateStatusText(
            session,
            checkId
        );
    }


    private string GetShortStepName(
        string checkId,
        string fallbackDisplayName
    )
    {
        switch (checkId)
        {
            case "ht_check_incoming_audio_format":
                return "Check receiver audio format";

            case "ht_action_restore_multichannel_source":
                return "Restore surround output";

            case "ht_check_projected_image_geometry":
                return "Check projected picture size";

            case "ht_action_restore_picture_geometry":
                return "Restore picture size";

            case "ht_check_listening_mode":
                return "Check receiver listening mode";

            case "ht_action_set_multichannel_mode":
                return "Restore surround mode";

            case "ht_check_internal_speaker_test":
                return "Run speaker test";

            case "ht_action_restore_speaker_configuration":
                return "Restore speaker setup";

            case "ht_verify_original_goal":
                return "Verify picture + surround";
        }

        if (
            !string.IsNullOrWhiteSpace(
                fallbackDisplayName
            )
        )
        {
            return fallbackDisplayName;
        }

        return GetCatalogueDisplayName(checkId);
    }


    // =========================================================
    // WHY
    // =========================================================

    private string GetWhyText(
        string checkId
    )
    {
        string specificReason;

        switch (checkId)
        {
            case "ht_check_incoming_audio_format":

                specificReason =
                    "Confirm the incoming audio format before changing receiver or speaker settings.";

                break;


            case "ht_action_restore_multichannel_source":

                specificReason =
                    "Stereo / 2-channel evidence indicates the source should be restored to multichannel output.";

                break;


            case "ht_check_projected_image_geometry":

                specificReason =
                    "The audio source path has been checked. Now confirm whether the projected picture fills the intended screen area.";

                break;


            case "ht_action_restore_picture_geometry":

                specificReason =
                    "The picture-size check indicates the projected image is too small and should be corrected.";

                break;


            case "ht_check_listening_mode":

                specificReason =
                    "Picture size has been addressed. The receiver listening mode is still uncertain and should be checked next.";

                break;


            case "ht_action_set_multichannel_mode":

                specificReason =
                    "The listening-mode check found a mismatch, so the receiver should be restored to a multichannel surround mode.";

                break;


            case "ht_check_internal_speaker_test":

                specificReason =
                    "Source audio and receiver mode have been addressed. The speaker path should now be tested.";

                break;


            case "ht_action_restore_speaker_configuration":

                specificReason =
                    "The speaker test indicates a speaker-path or configuration problem that still needs correction.";

                break;


            case "ht_verify_original_goal":

                specificReason =
                    "All tracked issues are cleared. Confirm that full-size picture and surround audio now work together.";

                break;


            default:

                TroubleshootingCheckDefinition definition =
                    GetCatalogueDefinition(
                        checkId
                    );

                if (
                    definition != null &&
                    !string.IsNullOrWhiteSpace(
                        definition.purpose
                    )
                )
                {
                    specificReason =
                        definition.purpose;
                }
                else
                {
                    specificReason =
                        "This is the next eligible troubleshooting step.";
                }

                break;
        }

        string experimentReason =
            GetConditionSelectionReason();

        if (
            string.IsNullOrWhiteSpace(
                experimentReason
            )
        )
        {
            return specificReason;
        }

        return
            specificReason +
            "\n" +
            experimentReason;
    }


    private string GetConditionSelectionReason()
    {
        if (experimentModeController == null)
        {
            return "";
        }

        switch (
            experimentModeController.ActiveCondition
        )
        {
            case ContextLensExperimentCondition.A_AI_Baseline:

                return
                    "AI baseline selected this from the currently eligible steps.";


            case ContextLensExperimentCondition.B_FixedOrder:

                return
                    "This is the next eligible step in the active fixed sequence.";


            case ContextLensExperimentCondition.C_Adaptive:

                return
                    "The adaptive selector prioritized this using diagnostic value and estimated effort.";
        }

        return "";
    }


    // =========================================================
    // SOURCE
    // =========================================================

    private void UpdateSourceText(
        TroubleshootingSessionState session,
        string checkId
    )
    {
        if (sourceText == null)
        {
            return;
        }

        if (IsHomeTheaterSession(session))
        {
            if (
                checkId ==
                "ht_verify_original_goal"
            )
            {
                sourceText.text =
                    "SOURCE\n" +
                    "ContextLens verification protocol";
            }
            else if (
                checkId.Contains("picture")
            )
            {
                sourceText.text =
                    "SOURCE\n" +
                    "Home Theater benchmark • Picture";
            }
            else
            {
                sourceText.text =
                    "SOURCE\n" +
                    "Home Theater benchmark • Surround audio";
            }

            return;
        }

        TroubleshootingCheckDefinition definition =
            GetCatalogueDefinition(checkId);

        if (definition == null)
        {
            sourceText.text =
                "SOURCE\nDocumentation source unavailable.";

            return;
        }

        string sourceDescription =
            definition.sourceTitle;

        if (
            !string.IsNullOrWhiteSpace(
                definition.sourceSection
            )
        )
        {
            if (
                !string.IsNullOrWhiteSpace(
                    sourceDescription
                )
            )
            {
                sourceDescription += " • ";
            }

            sourceDescription +=
                definition.sourceSection;
        }

        if (
            string.IsNullOrWhiteSpace(
                sourceDescription
            )
        )
        {
            sourceDescription =
                "ContextLens active troubleshooting knowledge";
        }

        sourceText.text =
            "SOURCE\n" +
            sourceDescription;
    }


    // =========================================================
    // STATUS
    // =========================================================

    private void UpdateStatusText(
        TroubleshootingSessionState session,
        string checkId
    )
    {
        if (statusText == null)
        {
            return;
        }

        if (session.isResolved)
        {
            statusText.text =
                "STATUS\n" +
                "Goal verified successfully\n" +
                "Session complete";

            return;
        }

        if (
            checkId ==
            "ht_check_incoming_audio_format"
        )
        {
            statusText.text =
                "STATUS\n" +
                "Scan the receiver display.";

            return;
        }

        if (
            checkId ==
            "ht_verify_original_goal"
        )
        {
            statusText.text =
                "STATUS\n" +
                "Ready for final verification.";

            return;
        }

        statusText.text =
            "STATUS\n" +
            "In progress";
    }


    // =========================================================
    // PROGRESS PANEL
    // =========================================================

    private void UpdateProgressPanel(
        TroubleshootingSessionState session,
        TroubleshootingSelectionResult selection
    )
    {
        if (progressTitleText != null)
        {
            progressTitleText.text =
                "EVIDENCE & PROGRESS";
        }

        if (progressSummaryText == null)
        {
            return;
        }

        if (!IsHomeTheaterSession(session))
        {
            progressSummaryText.text =
                "Current evidence is tracked as troubleshooting progresses.";

            return;
        }

        string activeConditionId =
            GetConditionForStep(
                selection == null
                    ? ""
                    : selection.selectedCheckId
            );

        string pictureLine =
            BuildConditionProgressLine(
                session,
                "Picture size",
                "picture_sizing_mismatch",
                activeConditionId
            );

        string sourceLine =
            BuildConditionProgressLine(
                session,
                "Surround source",
                "source_not_multichannel",
                activeConditionId
            );

        string listeningLine =
            BuildConditionProgressLine(
                session,
                "Listening mode",
                "listening_mode_mismatch",
                activeConditionId
            );

        string speakerLine =
            BuildConditionProgressLine(
                session,
                "Speaker path",
                "speaker_path_issue",
                activeConditionId
            );

        progressSummaryText.text =
            pictureLine +
            "\n" +
            sourceLine +
            "\n" +
            listeningLine +
            "\n" +
            speakerLine;
    }


    private string BuildConditionProgressLine(
        TroubleshootingSessionState session,
        string label,
        string conditionId,
        string activeConditionId
    )
    {
        SupportedConditionState condition =
            FindCondition(
                session,
                conditionId
            );

        if (condition == null)
        {
            return
                "○ " +
                label +
                ": Not tracked";
        }

        bool isActive =
            conditionId ==
            activeConditionId;

        string prefix =
            isActive
                ? "→ "
                : "• ";

        string stateText;

        switch (condition.presence)
        {
            case ConditionPresence.Present:

                stateText =
                    "Needs attention";

                break;


            case ConditionPresence.Absent:

                stateText =
                    "Cleared";

                break;


            default:

                stateText =
                    "Not checked";

                break;
        }

        return
            prefix +
            label +
            ": " +
            stateText;
    }


    private string GetConditionForStep(
        string checkId
    )
    {
        switch (checkId)
        {
            case "ht_check_incoming_audio_format":
            case "ht_action_restore_multichannel_source":

                return
                    "source_not_multichannel";


            case "ht_check_projected_image_geometry":
            case "ht_action_restore_picture_geometry":

                return
                    "picture_sizing_mismatch";


            case "ht_check_listening_mode":
            case "ht_action_set_multichannel_mode":

                return
                    "listening_mode_mismatch";


            case "ht_check_internal_speaker_test":
            case "ht_action_restore_speaker_configuration":

                return
                    "speaker_path_issue";
        }

        TroubleshootingCheckDefinition definition =
            GetCatalogueDefinition(
                checkId
            );

        if (
            definition != null &&
            definition.possibleResults != null
        )
        {
            foreach (
                TroubleshootingPossibleResult possibleResult
                in definition.possibleResults
            )
            {
                if (
                    possibleResult != null &&
                    !string.IsNullOrWhiteSpace(
                        possibleResult.affectedConditionId
                    )
                )
                {
                    return
                        possibleResult.affectedConditionId;
                }
            }
        }

        return "";
    }


    // =========================================================
    // VERIFICATION
    // =========================================================

    private void UpdateVerificationCard(
        TroubleshootingSessionState session
    )
    {
        if (verificationTitleText != null)
        {
            verificationTitleText.text =
                "VERIFICATION";
        }

        if (verificationBodyText == null)
        {
            return;
        }

        if (session.isResolved)
        {
            verificationBodyText.text =
                "✓ Original troubleshooting goal verified.";

            return;
        }

        switch (session.verificationStatus)
        {
            case VerificationStatus.Pending:

                verificationBodyText.text =
                    "All tracked issues are clear.\n" +
                    "Final functional verification is ready.";

                break;


            case VerificationStatus.VerifiedFailure:

                verificationBodyText.text =
                    "Verification failed.\n" +
                    "Continue troubleshooting.";

                break;


            case VerificationStatus.VerifiedSuccess:

                verificationBodyText.text =
                    "✓ Original troubleshooting goal verified.";

                break;


            default:

                verificationBodyText.text =
                    "Final verification will become available after the tracked issues are resolved.";

                break;
        }
    }


    // =========================================================
    // SESSION FOOTER
    // =========================================================

    private void UpdateSessionFooter(
        TroubleshootingSessionState session
    )
    {
        if (evidenceTitleText != null)
        {
            evidenceTitleText.text =
                "SESSION";
        }

        if (evidenceSummaryText == null)
        {
            return;
        }

        int evidenceCount =
            session.observations == null
                ? 0
                : session.observations.Count;

        int remainingCount =
            session.remainingSupportedConditions == null
                ? 0
                : session.remainingSupportedConditions.Count;

        evidenceSummaryText.text =
            "Evidence: " +
            evidenceCount +
            "  •  Remaining issues: " +
            remainingCount;
    }


    // =========================================================
    // WAITING STATE
    // =========================================================

    private void ShowWaitingForSelection(
        TroubleshootingSessionState session
    )
    {
        if (currentStepText != null)
        {
            currentStepText.text =
                "CURRENT STEP\n" +
                "Waiting for next troubleshooting step";
        }

        if (whyText != null)
        {
            whyText.text =
                "WHY THIS STEP?\n" +
                "ContextLens is waiting for the active controller to select an eligible step.";
        }

        if (sourceText != null)
        {
            sourceText.text =
                "SOURCE\n" +
                "Waiting for active knowledge";
        }

        if (statusText != null)
        {
            statusText.text =
                "STATUS\n" +
                "Waiting";
        }
    }


    // =========================================================
    // COMPLETED STATE
    // =========================================================

    private void ShowCompletedState(
        TroubleshootingSessionState session
    )
    {
        if (currentStepText != null)
        {
            currentStepText.text =
                "CURRENT STEP\n" +
                "Troubleshooting complete";
        }

        if (whyText != null)
        {
            whyText.text =
                "WHY THIS STEP?\n" +
                "The original troubleshooting goal was explicitly verified.";
        }

        if (sourceText != null)
        {
            sourceText.text =
                "SOURCE\n" +
                "ContextLens verification protocol";
        }

        if (statusText != null)
        {
            statusText.text =
                "STATUS\n" +
                "✓ Verified";
        }

        if (verificationTitleText != null)
        {
            verificationTitleText.text =
                "VERIFICATION";
        }

        if (verificationBodyText != null)
        {
            verificationBodyText.text =
                "✓ Original troubleshooting goal verified successfully.";
        }
    }


    // =========================================================
    // NO SESSION
    // =========================================================

    private void ShowNoSessionState(
        string message
    )
    {
        if (deviceNameText != null)
        {
            deviceNameText.text =
                "No device selected";
        }

        if (deviceSubtitleText != null)
        {
            deviceSubtitleText.text =
                "";
        }

        if (deviceVerifiedText != null)
        {
            deviceVerifiedText.text =
                "";
        }

        if (currentStepText != null)
        {
            currentStepText.text =
                "CURRENT STEP\n" +
                message;
        }

        if (whyText != null)
        {
            whyText.text =
                "WHY THIS STEP?\n" +
                "Scan a device and start troubleshooting to begin.";
        }

        if (sourceText != null)
        {
            sourceText.text =
                "SOURCE\n" +
                "No active knowledge";
        }

        if (statusText != null)
        {
            statusText.text =
                "STATUS\n" +
                "Waiting";
        }

        if (progressTitleText != null)
        {
            progressTitleText.text =
                "EVIDENCE & PROGRESS";
        }

        if (progressSummaryText != null)
        {
            progressSummaryText.text =
                "No troubleshooting evidence yet.";
        }

        if (verificationTitleText != null)
        {
            verificationTitleText.text =
                "VERIFICATION";
        }

        if (verificationBodyText != null)
        {
            verificationBodyText.text =
                "Scan a device and start troubleshooting to begin.";
        }

        if (evidenceTitleText != null)
        {
            evidenceTitleText.text =
                "SESSION";
        }

        if (evidenceSummaryText != null)
        {
            evidenceSummaryText.text =
                "No active session";
        }

        if (visualContextLabel != null)
        {
            visualContextLabel.text =
                "DEVICE CONTEXT";
        }
    }


    // =========================================================
    // CATALOGUE HELPERS
    // =========================================================

    private TroubleshootingCheckDefinition
        GetCatalogueDefinition(
            string checkId
        )
    {
        if (
            string.IsNullOrWhiteSpace(
                checkId
            )
        )
        {
            return null;
        }

        /*
         * Prefer the active knowledge router.
         *
         * This supports:
         * - curated Home Theater knowledge
         * - pre-indexed retrieved knowledge
         * - future live retrieval
         *
         * The UI therefore displays the same definition that the
         * controller and selector are actually using.
         */
        if (knowledgeRouter != null)
        {
            TroubleshootingCheckDefinition
                routerDefinition =
                    knowledgeRouter
                        .GetActiveCheckById(
                            checkId
                        );

            if (routerDefinition != null)
            {
                return routerDefinition;
            }
        }

        /*
         * Preserve direct Home Theater lookup as a compatibility
         * fallback for the existing validated benchmark UI.
         */
        if (
            checkId.StartsWith("ht_") &&
            homeTheaterCatalogue != null
        )
        {
            TroubleshootingCheckDefinition
                homeDefinition =
                    homeTheaterCatalogue
                        .GetCheckById(
                            checkId
                        );

            if (homeDefinition != null)
            {
                return homeDefinition;
            }
        }

        /*
         * Preserve the legacy Epson catalogue fallback.
         */
        if (epsonCatalogue != null)
        {
            TroubleshootingCheckDefinition
                epsonDefinition =
                    epsonCatalogue
                        .GetCheckById(
                            checkId
                        );

            if (epsonDefinition != null)
            {
                return epsonDefinition;
            }
        }

        /*
         * Final generic fallback:
         * search the controller's active entries.
         */
        if (troubleshootingController != null)
        {
            System.Collections.Generic.List<
                TroubleshootingCheckDefinition
            > activeEntries =
                troubleshootingController
                    .GetActiveCatalogueEntries();

            if (activeEntries != null)
            {
                foreach (
                    TroubleshootingCheckDefinition entry
                    in activeEntries
                )
                {
                    if (
                        entry != null &&
                        entry.checkId == checkId
                    )
                    {
                        return entry;
                    }
                }
            }
        }

        return null;
    }


    private string GetCatalogueDisplayName(
        string checkId
    )
    {
        TroubleshootingCheckDefinition definition =
            GetCatalogueDefinition(
                checkId
            );

        if (
            definition == null ||
            string.IsNullOrWhiteSpace(
                definition.displayName
            )
        )
        {
            return checkId;
        }

        return definition.displayName;
    }


    // =========================================================
    // SESSION HELPERS
    // =========================================================

    private bool IsHomeTheaterSession(
        TroubleshootingSessionState session
    )
    {
        if (session == null)
        {
            return false;
        }


        if (
            !string.IsNullOrWhiteSpace(
                session.selectedDeviceId
            )
        )
        {
            string normalizedId =
                session.selectedDeviceId
                    .ToLowerInvariant();

            if (
                normalizedId.Contains(
                    "home_theater"
                ) ||
                normalizedId.Contains(
                    "arcam"
                )
            )
            {
                return true;
            }
        }


        if (
            !string.IsNullOrWhiteSpace(
                session.selectedDeviceModel
            )
        )
        {
            string normalizedModel =
                session.selectedDeviceModel
                    .ToLowerInvariant();

            if (
                normalizedModel.Contains(
                    "arcam"
                ) ||
                normalizedModel.Contains(
                    "sxrd"
                )
            )
            {
                return true;
            }
        }


        return false;
    }


    private SupportedConditionState FindCondition(
        TroubleshootingSessionState session,
        string conditionId
    )
    {
        if (
            session == null ||
            session.supportedConditions == null ||
            string.IsNullOrWhiteSpace(
                conditionId
            )
        )
        {
            return null;
        }

        foreach (
            SupportedConditionState condition
            in session.supportedConditions
        )
        {
            if (
                condition != null &&
                condition.conditionId ==
                conditionId
            )
            {
                return condition;
            }
        }

        return null;
    }


    // =========================================================
    // DEVELOPMENT
    // =========================================================

    [ContextMenu(
        "DEV - Refresh Troubleshooting UI"
    )]
    public void DevRefreshTroubleshootingUI()
    {
        RefreshUI();

        Debug.Log(
            "ContextLens polished troubleshooting UI refreshed."
        );
    }
}
