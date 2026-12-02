using System.Collections.Generic;
using UnityEngine;

public class HomeTheaterTroubleshootingCatalogue : MonoBehaviour
{
    // =========================================================
    // CURATED HOME-THEATER KNOWLEDGE
    // =========================================================

    [Header("ContextLens Curated Home Theater Knowledge")]
    [SerializeField]
    private List<TroubleshootingCheckDefinition> catalogue =
        new List<TroubleshootingCheckDefinition>();


    public List<TroubleshootingCheckDefinition> Catalogue
    {
        get { return catalogue; }
    }


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        BuildCatalogue();
    }


    // =========================================================
    // BUILD CATALOGUE
    // =========================================================

    private void BuildCatalogue()
    {
        catalogue.Clear();


        // =====================================================
        // HT0
        // REQUESTED ENTERTAINMENT SOURCE / MODE MISMATCH
        // =====================================================

        TroubleshootingCheckDefinition checkSource =
            CreateCheck(
                "ht_check_receiver_source",
                TroubleshootingStepType.DiagnosticCheck,
                "Scan the receiver's current source",
                "Read the receiver display and compare the active input with the source the user actually wants to use.",
                1.5f,
                "HT0 - Requested source mismatch"
            );


        AddResult(
            checkSource,
            "source_matches",
            "The receiver is already on the requested source.",
            "source_mode_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            checkSource,
            "source_mismatch",
            "The receiver is on a different source than the one requested.",
            "source_mode_mismatch",
            ConditionPresence.Present
        );


        AddResult(
            checkSource,
            "source_unclear",
            "The source label cannot be read confidently.",
            "source_mode_mismatch",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkSource
        );


        TroubleshootingCheckDefinition actionSource =
            CreateCheck(
                "ht_action_select_requested_source",
                TroubleshootingStepType.CorrectiveAction,
                "Switch to the requested entertainment source",
                "Use the receiver controls or remote to select the source requested by the user.",
                3.0f,
                "HT0 - Requested source mismatch",
                "source_mode_mismatch_present"
            );


        AddResult(
            actionSource,
            "requested_source_selected",
            "The requested source is now selected.",
            "source_mode_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            actionSource,
            "source_change_failed",
            "The requested source could not be selected.",
            "source_mode_mismatch",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionSource
        );


        // =====================================================
        // HT1
        // PICTURE EXISTS BUT DISPLAY SIZE / GEOMETRY IS WRONG
        // =====================================================

        TroubleshootingCheckDefinition checkGeometry =
            CreateCheck(
                "ht_check_projected_image_geometry",
                TroubleshootingStepType.DiagnosticCheck,
                "Inspect the projected image size",
                "Because a valid image is already visible, inspect picture geometry before checking the entire HDMI or power path.",
                1.8f,
                "HT1 - Incorrect picture size"
            );


        AddResult(
            checkGeometry,
            "geometry_correct",
            "The projected image appears to have the expected size and aspect.",
            "picture_sizing_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            checkGeometry,
            "geometry_wrong",
            "A valid image is visible but its size, aspect, or display geometry is incorrect.",
            "picture_sizing_mismatch",
            ConditionPresence.Present
        );


        AddResult(
            checkGeometry,
            "geometry_unclear",
            "The projected image geometry cannot be determined confidently.",
            "picture_sizing_mismatch",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkGeometry
        );


        TroubleshootingCheckDefinition actionGeometry =
            CreateCheck(
                "ht_action_restore_picture_geometry",
                TroubleshootingStepType.CorrectiveAction,
                "Show the projector remote and restore the picture size",
                "Use the applicable image-size, aspect, zoom, or display control identified for the current projector setup.",
                4.0f,
                "HT1 - Incorrect picture size",
                "picture_sizing_mismatch_present"
            );


        AddResult(
            actionGeometry,
            "picture_restored",
            "The projected picture now has the expected size and geometry.",
            "picture_sizing_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            actionGeometry,
            "picture_still_wrong",
            "The projected picture is still incorrectly sized.",
            "picture_sizing_mismatch",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionGeometry
        );


        // =====================================================
        // HT2
        // FRONT AUDIO WORKS BUT SURROUND DOES NOT
        //
        // IMPORTANT:
        // Do not jump directly to speaker wiring.
        //
        // First distinguish:
        // - source is only stereo
        // - listening mode mismatch
        // - actual speaker-path/configuration problem
        // =====================================================

        TroubleshootingCheckDefinition checkIncomingFormat =
            CreateCheck(
                "ht_check_incoming_audio_format",
                TroubleshootingStepType.DiagnosticCheck,
                "Read the receiver's incoming audio format",
                "Determine whether the source is actually supplying multichannel audio before investigating speaker hardware.",
                1.6f,
                "HT2 - Surround audio diagnosis"
            );


        AddResult(
            checkIncomingFormat,
            "multichannel_input",
            "The receiver reports a multichannel input format.",
            "source_not_multichannel",
            ConditionPresence.Absent
        );


        AddResult(
            checkIncomingFormat,
            "stereo_input",
            "The receiver reports stereo or another non-multichannel input format.",
            "source_not_multichannel",
            ConditionPresence.Present
        );


        AddResult(
            checkIncomingFormat,
            "audio_format_unclear",
            "The incoming audio format cannot be read confidently.",
            "source_not_multichannel",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkIncomingFormat
        );


        // =====================================================
        // HT2
        // SOURCE IS ONLY SUPPLYING STEREO / NON-MULTICHANNEL
        //
        // This action is required before listening-mode checks.
        // The receiver cannot produce true multichannel playback
        // if the source itself is only supplying stereo.
        // =====================================================

        TroubleshootingCheckDefinition actionRestoreMultichannelSource =
            CreateCheck(
                "ht_action_restore_multichannel_source",
                TroubleshootingStepType.CorrectiveAction,
                "Restore multichannel output from the source",
                "Use the source device's audio-output or playback settings to send a supported multichannel format to the receiver before checking receiver listening modes or speaker hardware.",
                4.0f,
                "HT2 - Surround audio diagnosis",
                "source_not_multichannel_present"
            );


        AddResult(
            actionRestoreMultichannelSource,
            "multichannel_source_restored",
            "The source now supplies a multichannel audio format to the receiver.",
            "source_not_multichannel",
            ConditionPresence.Absent
        );


        AddResult(
            actionRestoreMultichannelSource,
            "multichannel_source_still_stereo",
            "The source is still supplying stereo or another non-multichannel format.",
            "source_not_multichannel",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionRestoreMultichannelSource
        );


        TroubleshootingCheckDefinition checkListeningMode =
            CreateCheck(
                "ht_check_listening_mode",
                TroubleshootingStepType.DiagnosticCheck,
                "Inspect the receiver's listening or decoding mode",
                "If multichannel content is available, determine whether the receiver is currently using a mode that suppresses or changes surround output.",
                2.0f,
                "HT2 - Surround audio diagnosis",
                "source_not_multichannel_absent"
            );


        AddResult(
            checkListeningMode,
            "mode_correct",
            "The current listening mode is appropriate for multichannel playback.",
            "listening_mode_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            checkListeningMode,
            "mode_mismatch",
            "The receiver is using a listening mode that does not match the desired multichannel playback.",
            "listening_mode_mismatch",
            ConditionPresence.Present
        );


        AddResult(
            checkListeningMode,
            "mode_unclear",
            "The current listening mode cannot be determined confidently.",
            "listening_mode_mismatch",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkListeningMode
        );


        TroubleshootingCheckDefinition actionListeningMode =
            CreateCheck(
                "ht_action_set_multichannel_mode",
                TroubleshootingStepType.CorrectiveAction,
                "Use the receiver controls to restore multichannel playback",
                "Show the receiver controls or remote and select the appropriate listening or decoding mode for the current source.",
                3.5f,
                "HT2 - Surround audio diagnosis",
                "listening_mode_mismatch_present"
            );


        AddResult(
            actionListeningMode,
            "multichannel_mode_restored",
            "The receiver is now using the intended multichannel playback mode.",
            "listening_mode_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            actionListeningMode,
            "mode_change_failed",
            "The multichannel playback mode could not be restored.",
            "listening_mode_mismatch",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionListeningMode
        );


        TroubleshootingCheckDefinition checkSpeakerPath =
            CreateCheck(
                "ht_check_internal_speaker_test",
                TroubleshootingStepType.DiagnosticCheck,
                "Run the receiver's speaker test",
                "Use the receiver's internal speaker test only after source format and listening mode no longer explain the missing surround channels.",
                6.0f,
                "HT2 - Surround audio diagnosis",
                "source_not_multichannel_absent",
                "listening_mode_mismatch_absent"
            );


        AddResult(
            checkSpeakerPath,
            "speaker_test_passes",
            "The expected speakers produce the receiver's internal test signal.",
            "speaker_path_issue",
            ConditionPresence.Absent
        );


        AddResult(
            checkSpeakerPath,
            "speaker_test_fails",
            "One or more expected speakers do not produce the internal test signal.",
            "speaker_path_issue",
            ConditionPresence.Present
        );


        AddResult(
            checkSpeakerPath,
            "speaker_test_unclear",
            "The speaker test result is unclear.",
            "speaker_path_issue",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkSpeakerPath
        );


        TroubleshootingCheckDefinition actionSpeakerConfig =
            CreateCheck(
                "ht_action_restore_speaker_configuration",
                TroubleshootingStepType.CorrectiveAction,
                "Review the receiver's speaker configuration",
                "Use the receiver's documented speaker configuration controls to restore the expected center and surround channel configuration.",
                7.0f,
                "HT2 - Surround audio diagnosis",
                "speaker_path_issue_present"
            );


        AddResult(
            actionSpeakerConfig,
            "speaker_configuration_restored",
            "The expected speaker configuration has been restored.",
            "speaker_path_issue",
            ConditionPresence.Absent
        );


        AddResult(
            actionSpeakerConfig,
            "speaker_configuration_unresolved",
            "The speaker-path problem remains unresolved.",
            "speaker_path_issue",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionSpeakerConfig
        );


        // =====================================================
        // HT3
        // PROJECTOR HAS POWER BUT VIDEO DISAPPEARS / NO SIGNAL
        //
        // We distinguish projector warning state from
        // receiver/source routing before blaming hardware.
        // =====================================================

        TroubleshootingCheckDefinition checkProjectorWarnings =
            CreateCheck(
                "ht_check_projector_warning_state",
                TroubleshootingStepType.DiagnosticCheck,
                "Inspect the projector's status indicators",
                "Determine whether the projector reports a hardware or protection warning before investigating the upstream signal path.",
                1.7f,
                "HT3 - Controlled signal-loss case"
            );


        AddResult(
            checkProjectorWarnings,
            "no_projector_warning",
            "The projector is powered and no relevant hardware warning is visible.",
            "projector_hardware_warning",
            ConditionPresence.Absent
        );


        AddResult(
            checkProjectorWarnings,
            "projector_warning_present",
            "A projector warning indicator is present.",
            "projector_hardware_warning",
            ConditionPresence.Present
        );


        AddResult(
            checkProjectorWarnings,
            "warning_unclear",
            "The projector indicator state cannot be interpreted confidently.",
            "projector_hardware_warning",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkProjectorWarnings
        );


        TroubleshootingCheckDefinition checkSignalRoute =
            CreateCheck(
                "ht_check_receiver_signal_route",
                TroubleshootingStepType.DiagnosticCheck,
                "Inspect the receiver's active video source",
                "With the projector powered and no hardware warning observed, inspect whether the receiver is routing an active video source.",
                2.0f,
                "HT3 - Controlled signal-loss case",
                "projector_hardware_warning_absent"
            );


        AddResult(
            checkSignalRoute,
            "signal_route_correct",
            "The expected active video source is selected.",
            "signal_route_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            checkSignalRoute,
            "signal_route_wrong",
            "The receiver is on an inactive or incorrect video source.",
            "signal_route_mismatch",
            ConditionPresence.Present
        );


        AddResult(
            checkSignalRoute,
            "signal_route_unclear",
            "The active video route cannot be determined confidently.",
            "signal_route_mismatch",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkSignalRoute
        );


        TroubleshootingCheckDefinition actionSignalRoute =
            CreateCheck(
                "ht_action_restore_signal_route",
                TroubleshootingStepType.CorrectiveAction,
                "Restore the intended video source",
                "Use the receiver controls or remote to return to the active source that should feed the projector.",
                3.0f,
                "HT3 - Controlled signal-loss case",
                "signal_route_mismatch_present"
            );


        AddResult(
            actionSignalRoute,
            "video_route_restored",
            "The intended video source is active again.",
            "signal_route_mismatch",
            ConditionPresence.Absent
        );


        AddResult(
            actionSignalRoute,
            "video_route_not_restored",
            "The expected video signal did not return.",
            "signal_route_mismatch",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionSignalRoute
        );


        // =====================================================
        // HT4
        // CONTROLLED PROJECTOR DIAGNOSTIC EVIDENCE REPLAY
        //
        // Never deliberately overheat or damage the projector.
        // =====================================================

        TroubleshootingCheckDefinition checkDiagnosticPattern =
            CreateCheck(
                "ht_check_projector_diagnostic_pattern",
                TroubleshootingStepType.DiagnosticCheck,
                "Interpret the projector warning indicators",
                "Compare the observed or replayed indicator pattern with the reviewed projector diagnostic knowledge.",
                2.2f,
                "HT4 - Controlled projector diagnostic replay"
            );


        AddResult(
            checkDiagnosticPattern,
            "diagnostic_condition_present",
            "The indicator pattern matches a documented diagnostic condition.",
            "projector_diagnostic_condition",
            ConditionPresence.Present
        );


        AddResult(
            checkDiagnosticPattern,
            "diagnostic_condition_absent",
            "The indicator pattern does not show the selected diagnostic condition.",
            "projector_diagnostic_condition",
            ConditionPresence.Absent
        );


        AddResult(
            checkDiagnosticPattern,
            "diagnostic_pattern_unclear",
            "The indicator pattern cannot be interpreted confidently.",
            "projector_diagnostic_condition",
            ConditionPresence.Unknown
        );


        catalogue.Add(
            checkDiagnosticPattern
        );


        TroubleshootingCheckDefinition actionSafeInspection =
            CreateCheck(
                "ht_action_safe_projector_inspection",
                TroubleshootingStepType.CorrectiveAction,
                "Perform the safe documented projector inspection",
                "Power down the projector and inspect only user-serviceable ventilation, filter, cover, or related areas permitted by the reviewed documentation.",
                8.0f,
                "HT4 - Controlled projector diagnostic replay",
                "projector_diagnostic_condition_present"
            );


        AddResult(
            actionSafeInspection,
            "safe_inspection_completed",
            "The controlled diagnostic inspection has been completed.",
            "projector_diagnostic_condition",
            ConditionPresence.Absent
        );


        AddResult(
            actionSafeInspection,
            "diagnostic_condition_unresolved",
            "The diagnostic condition remains unresolved.",
            "projector_diagnostic_condition",
            ConditionPresence.Present
        );


        catalogue.Add(
            actionSafeInspection
        );


        // =====================================================
        // FINAL FUNCTIONAL VERIFICATION
        //
        // This is deliberately separate from performing
        // corrective actions.
        // =====================================================

        TroubleshootingCheckDefinition verifyGoal =
            CreateCheck(
                "ht_verify_original_goal",
                TroubleshootingStepType.FunctionalVerification,
                "Verify the original home-theater goal",
                "Confirm that the user's requested picture, source, and audio behavior actually work after all tracked conditions are resolved.",
                5.0f,
                "ContextLens functional verification protocol",
                "all_supported_conditions_absent"
            );


        catalogue.Add(
            verifyGoal
        );


        Debug.Log(
            "ContextLens Home Theater Catalogue: created " +
            catalogue.Count +
            " curated checks/actions."
        );
    }


    // =========================================================
    // HELPERS
    // =========================================================

    private TroubleshootingCheckDefinition CreateCheck(
        string checkId,
        TroubleshootingStepType stepType,
        string displayName,
        string purpose,
        float estimatedEffortSeconds,
        string sourceSection,
        params string[] prerequisites)
    {
        TroubleshootingCheckDefinition entry =
            new TroubleshootingCheckDefinition();


        entry.checkId =
            checkId;


        entry.stepType =
            stepType;


        entry.displayName =
            displayName;


        entry.purpose =
            purpose;


        entry.estimatedEffortSeconds =
            estimatedEffortSeconds;


        /*
         * For the curated hero demonstration we are explicit
         * that the scenario pack was reviewed and prepared by us.
         *
         * Later we will replace/add the exact Arcam and Sony
         * manual references after confirming the model numbers.
         */

        entry.sourceTitle =
            "ContextLens Curated Home Theater Benchmark";


        entry.sourceSection =
            sourceSection;


        entry.sourceUrl =
            "";


        entry.prerequisites =
            new List<string>();


        entry.possibleResults =
            new List<TroubleshootingPossibleResult>();


        if (prerequisites != null)
        {
            foreach (
                string prerequisite
                in prerequisites
            )
            {
                if (
                    !string.IsNullOrWhiteSpace(
                        prerequisite
                    )
                )
                {
                    entry.prerequisites.Add(
                        prerequisite
                    );
                }
            }
        }


        return entry;
    }


    private void AddResult(
        TroubleshootingCheckDefinition entry,
        string resultId,
        string displayText,
        string affectedConditionId,
        ConditionPresence resultingPresence)
    {
        if (entry == null)
        {
            return;
        }


        if (entry.possibleResults == null)
        {
            entry.possibleResults =
                new List<TroubleshootingPossibleResult>();
        }


        TroubleshootingPossibleResult result =
            new TroubleshootingPossibleResult();


        result.resultId =
            resultId;


        result.displayText =
            displayText;


        result.affectedConditionId =
            affectedConditionId;


        result.resultingPresence =
            resultingPresence;


        entry.possibleResults.Add(
            result
        );
    }


    // =========================================================
    // LOOKUP
    // =========================================================

    public TroubleshootingCheckDefinition GetCheckById(
        string checkId)
    {
        if (
            string.IsNullOrWhiteSpace(
                checkId
            )
        )
        {
            return null;
        }


        foreach (
            TroubleshootingCheckDefinition entry
            in catalogue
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


        return null;
    }


    // =========================================================
    // DEVELOPMENT
    // =========================================================

    [ContextMenu(
        "DEV - Rebuild Home Theater Catalogue"
    )]
    public void DevRebuildCatalogue()
    {
        BuildCatalogue();
    }


    [ContextMenu(
        "DEV - Log Home Theater Catalogue"
    )]
    public void DevLogCatalogue()
    {
        Debug.Log(
            "=== CONTEXTLENS HOME THEATER CATALOGUE ==="
        );


        foreach (
            TroubleshootingCheckDefinition entry
            in catalogue
        )
        {
            Debug.Log(
                entry.stepType +
                " | " +
                entry.checkId +
                " | " +
                entry.displayName +
                " | effort=" +
                entry.estimatedEffortSeconds
            );
        }


        Debug.Log(
            "Total entries: " +
            catalogue.Count
        );
    }
}