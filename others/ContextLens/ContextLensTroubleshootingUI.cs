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
            !response.success ||
            string.IsNullOrWhiteSpace(
                response.selectedCheckId
            )
        )
        {
            return null;
        }

        TroubleshootingSelectionResult result =
            new TroubleshootingSelectionResult();

        result.selectedCheckId =
            response.selectedCheckId;

        result.selectedDisplayName =
            response.selectedDisplayName;

        result.selectionReason =
            response.reasoning;

        result.contextVersion =
            response.contextVersion;

        if (
            string.IsNullOrWhiteSpace(
                result.selectedDisplayName
            )
        )
        {
            result.selectedDisplayName =
                GetCatalogueDisplayName(
                    result.selectedCheckId
                );
        }

        return result;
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
                "● Connected";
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
        bool isHomeTheater =
            IsHomeTheaterSession(session);

        if (deviceNameText != null)
        {
            if (isHomeTheater)
            {
                deviceNameText.text =
                    "Arcam FMJ + Sony SXRD";
            }
            else if (
                string.IsNullOrWhiteSpace(
                    session.selectedDeviceModel
                ) ||
                session.selectedDeviceModel ==
                    "Unknown device"
            )
            {
                deviceNameText.text =
                    "Waiting for device";
            }
            else
            {
                deviceNameText.text =
                    session.selectedDeviceModel;
            }
        }


        if (deviceSubtitleText != null)
        {
            if (isHomeTheater)
            {
                deviceSubtitleText.text =
                    "Home theater • Picture + surround issue";
            }
            else
            {
                bool isEpson =
                    !string.IsNullOrWhiteSpace(
                        session.selectedDeviceModel
                    ) &&
                    session.selectedDeviceModel
                        .ToLowerInvariant()
                        .Contains("epson");

                if (isEpson)
                {
                    deviceSubtitleText.text =
                        "Printer • device confirmed";
                }
                else
                {
                    deviceSubtitleText.text =
                        "Device • troubleshooting session";
                }
            }
        }


        if (deviceVerifiedText != null)
        {
            bool hasValidDevice =
                !string.IsNullOrWhiteSpace(
                    session.selectedDeviceModel
                ) &&
                session.selectedDeviceModel !=
                    "Unknown device";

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

                specificReason =
                    "This is the next eligible troubleshooting step.";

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
                    "This is the next eligible step in the fixed Home Theater sequence.";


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
                "Speaker setup",
                "speaker_path_issue",
                activeConditionId
            );

        string verificationLine =
            BuildVerificationProgressLine(
                session
            );

        progressSummaryText.text =
            pictureLine + "\n" +
            sourceLine + "\n" +
            listeningLine + "\n" +
            speakerLine + "\n" +
            verificationLine;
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

        string status;
        string color;

        if (condition == null)
        {
            status =
                "Not tracked";

            color =
                "#A9B7C4";
        }
        else if (
            condition.presence ==
            ConditionPresence.Absent
        )
        {
            status =
                "Resolved";

            color =
                "#77D7A8";
        }
        else if (
            condition.presence ==
            ConditionPresence.Present
        )
        {
            status =
                "Needs correction";

            color =
                "#F4C75B";
        }
        else if (
            conditionId ==
            activeConditionId
        )
        {
            status =
                "Check next";

            color =
                "#8EDFFF";
        }
        else
        {
            status =
                "Not checked";

            color =
                "#A9B7C4";
        }

        return
            label +
            "  —  " +
            "<color=" +
            color +
            ">" +
            status +
            "</color>";
    }


    private string BuildVerificationProgressLine(
        TroubleshootingSessionState session
    )
    {
        string status;
        string color;

        if (
            session.verificationStatus ==
            VerificationStatus.VerifiedSuccess
        )
        {
            status =
                "Verified";

            color =
                "#77D7A8";
        }
        else if (
            session.verificationStatus ==
            VerificationStatus.Pending
        )
        {
            status =
                "Ready";

            color =
                "#8EDFFF";
        }
        else if (
            session.verificationStatus ==
            VerificationStatus.VerifiedFailure
        )
        {
            status =
                "Failed";

            color =
                "#F4C75B";
        }
        else if (
            session.verificationStatus ==
            VerificationStatus.Uncertain
        )
        {
            status =
                "Uncertain";

            color =
                "#F4C75B";
        }
        else
        {
            status =
                "Pending";

            color =
                "#A9B7C4";
        }

        return
            "Final verification  —  " +
            "<color=" +
            color +
            ">" +
            status +
            "</color>";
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

        return "";
    }


    private SupportedConditionState FindCondition(
        TroubleshootingSessionState session,
        string conditionId
    )
    {
        if (
            session == null ||
            session.supportedConditions == null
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
    // VERIFICATION CARD
    // =========================================================

    private void UpdateVerificationCard(
        TroubleshootingSessionState session
    )
    {
        if (
            verificationTitleText == null ||
            verificationBodyText == null
        )
        {
            return;
        }

        if (session.isResolved)
        {
            verificationTitleText.text =
                "Goal verified successfully";

            verificationBodyText.text =
                "Picture size and surround audio work. Session complete.";

            return;
        }

        switch (session.verificationStatus)
        {
            case VerificationStatus.Pending:

                verificationTitleText.text =
                    "Ready for final verification";

                verificationBodyText.text =
                    "Confirm that full-size picture and surround audio now work together.";

                break;


            case VerificationStatus.VerifiedFailure:

                verificationTitleText.text =
                    "Verification failed";

                verificationBodyText.text =
                    "The original Home Theater problem is still present.";

                break;


            case VerificationStatus.Uncertain:

                verificationTitleText.text =
                    "Verification uncertain";

                verificationBodyText.text =
                    "More evidence is required before the session can finish.";

                break;


            default:

                verificationTitleText.text =
                    "Verification pending";

                verificationBodyText.text =
                    "Complete the remaining troubleshooting checks before final verification.";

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
            GetModeLabel() +
            "\n" +
            "Evidence: " +
            evidenceCount +
            "   •   Issues left: " +
            remainingCount +
            "\n" +
            "Verification: " +
            session.verificationStatus;
    }


    private string GetModeLabel()
    {
        if (experimentModeController == null)
        {
            return
                "Mode not selected";
        }

        switch (
            experimentModeController.ActiveCondition
        )
        {
            case ContextLensExperimentCondition.A_AI_Baseline:

                return
                    "Mode A • AI baseline";


            case ContextLensExperimentCondition.B_FixedOrder:

                return
                    "Mode B • Fixed order";


            case ContextLensExperimentCondition.C_Adaptive:

                return
                    "Mode C • Adaptive";
        }

        return
            experimentModeController
                .ActiveCondition
                .ToString();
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
                "COMPLETE\n" +
                "Troubleshooting complete";
        }

        if (whyText != null)
        {
            whyText.text =
                "RESULT\n" +
                "Picture size and surround audio were verified.";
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
                "Goal verified successfully\n" +
                "Session complete";
        }

        if (visualContextLabel != null)
        {
            visualContextLabel.text =
                "GOAL VERIFIED";
        }

        UpdateProgressPanel(
            session,
            null
        );

        UpdateVerificationCard(
            session
        );

        UpdateSessionFooter(
            session
        );
    }


    // =========================================================
    // WAITING FOR SELECTION
    // =========================================================

    private void ShowWaitingForSelection(
        TroubleshootingSessionState session
    )
    {
        if (currentStepText != null)
        {
            currentStepText.text =
                "CURRENT STEP\n" +
                "Selecting the next evidence-based check...";
        }

        if (whyText != null)
        {
            if (
                experimentModeController != null &&
                experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline
            )
            {
                whyText.text =
                    "WHY THIS STEP?\n" +
                    "Waiting for the AI baseline decision.";
            }
            else
            {
                whyText.text =
                    "WHY THIS STEP?\n" +
                    "Waiting for the next experiment decision.";
            }
        }

        if (sourceText != null)
        {
            sourceText.text =
                "SOURCE\n" +
                "Waiting for troubleshooting source.";
        }

        if (statusText != null)
        {
            statusText.text =
                "STATUS\n" +
                "Selecting next step...";
        }
    }


    // =========================================================
    // NO SESSION
    // =========================================================

    private void ShowNoSessionState(
        string message
    )
    {
        /*
         * IMPORTANT:
         *
         * Clear all stale device-specific text.
         *
         * This prevents old Epson development text from
         * appearing before a real device/session exists.
         */

        if (deviceNameText != null)
        {
            deviceNameText.text =
                "Waiting for device";
        }

        if (deviceSubtitleText != null)
        {
            deviceSubtitleText.text =
                "Scan a device to begin";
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
                "No active troubleshooting decision.";
        }

        if (sourceText != null)
        {
            sourceText.text =
                "SOURCE\n" +
                "No source selected.";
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
                "Verification pending";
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

        if (epsonCatalogue != null)
        {
            return
                epsonCatalogue
                    .GetCheckById(
                        checkId
                    );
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