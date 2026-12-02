using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

public class ContextLensExperimentLogger : MonoBehaviour
{
    [Header("References")]
    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;

    [SerializeField]
    private TroubleshootingController troubleshootingController;


    [Header("Experiment Participant")]
    [SerializeField]
    private string participantId = "P001";


    [Header("Automatic Experiment Logging")]
    [SerializeField]
    private bool autoStartOnFirstSelectedStep = true;

    [SerializeField]
    private bool autoExportWhenSessionCompletes = true;

    [SerializeField]
    private bool autoStopAfterExport = true;


    [Header("Logging State")]
    [SerializeField]
    private bool isLogging = false;

    [SerializeField]
    private List<ContextLensExperimentLogEntry> entries =
        new List<ContextLensExperimentLogEntry>();


    [Header("Current Logged Trial")]
    [SerializeField]
    private string activeLoggedTrialId = "";

    [SerializeField]
    private string activeLoggedConditionName = "";

    [SerializeField]
    private string loggingStartTimestampUtc = "";


    [Header("Latest Export")]
    [SerializeField]
    private string latestExportPath = "";


    public bool IsLogging
    {
        get { return isLogging; }
    }


    public List<ContextLensExperimentLogEntry> Entries
    {
        get { return entries; }
    }


    public string LatestExportPath
    {
        get { return latestExportPath; }
    }


    // =========================================================
    // UNITY STARTUP
    // =========================================================

    private void Awake()
    {
        EnsureReferencesAvailable();

        /*
         * If Unity recompiles scripts while Play Mode is active,
         * serialized fields survive but ordinary runtime DateTime
         * variables may not.
         *
         * Recover the authoritative trial metadata from the actual
         * log entries.
         */
        RecoverLoggingMetadataFromEntries();
    }


    // =========================================================
    // REFERENCES
    // =========================================================

    private bool EnsureReferencesAvailable()
    {
        if (experimentModeController == null)
        {
            experimentModeController =
                GetComponent<ContextLensExperimentModeController>();
        }


        if (troubleshootingController == null)
        {
            troubleshootingController =
                GetComponent<TroubleshootingController>();
        }


        if (experimentModeController == null)
        {
            Debug.LogError(
                "Experiment Logger: " +
                "ContextLensExperimentModeController was not found."
            );

            return false;
        }


        if (troubleshootingController == null)
        {
            Debug.LogError(
                "Experiment Logger: " +
                "TroubleshootingController was not found."
            );

            return false;
        }


        return true;
    }


    // =========================================================
    // RECOVER SERIALIZED LOGGING STATE
    // =========================================================

    private void RecoverLoggingMetadataFromEntries()
    {
        if (entries == null ||
            entries.Count == 0)
        {
            return;
        }


        /*
         * The entries themselves are the authoritative
         * record of which trial and condition were logged.
         */
        foreach (
            ContextLensExperimentLogEntry entry
            in entries)
        {
            if (entry == null)
            {
                continue;
            }


            if (!string.IsNullOrEmpty(
                    entry.trialId))
            {
                activeLoggedTrialId =
                    entry.trialId;

                break;
            }
        }


        /*
         * Prefer a real selected step because that proves
         * which experiment condition actually produced the
         * troubleshooting decision.
         */
        foreach (
            ContextLensExperimentLogEntry entry
            in entries)
        {
            if (entry == null)
            {
                continue;
            }


            if (entry.eventType ==
                ExperimentEventType.StepSelected)
            {
                activeLoggedConditionName =
                    entry.condition.ToString();

                break;
            }
        }


        /*
         * If no StepSelected entry exists yet,
         * use ConditionSelected.
         */
        if (string.IsNullOrEmpty(
                activeLoggedConditionName))
        {
            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                if (entry.eventType ==
                    ExperimentEventType.ConditionSelected)
                {
                    activeLoggedConditionName =
                        entry.condition.ToString();

                    break;
                }
            }
        }


        /*
         * Last fallback: use the first valid entry.
         */
        if (string.IsNullOrEmpty(
                activeLoggedConditionName))
        {
            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                activeLoggedConditionName =
                    entry.condition.ToString();

                break;
            }
        }


        /*
         * Recover the start time from SessionStarted.
         */
        foreach (
            ContextLensExperimentLogEntry entry
            in entries)
        {
            if (entry == null)
            {
                continue;
            }


            if (entry.eventType ==
                    ExperimentEventType.SessionStarted &&
                !string.IsNullOrEmpty(
                    entry.timestampUtc))
            {
                loggingStartTimestampUtc =
                    entry.timestampUtc;

                break;
            }
        }
    }


    // =========================================================
    // AUTOMATIC START
    // =========================================================

    private bool EnsureLoggingForCurrentTrial()
    {
        if (!EnsureReferencesAvailable())
        {
            return false;
        }


        if (!troubleshootingController.HasActiveSession())
        {
            return false;
        }


        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;


        if (session == null)
        {
            return false;
        }


        RecoverLoggingMetadataFromEntries();


        /*
         * Already logging this exact trial.
         */
        if (isLogging &&
            activeLoggedTrialId ==
                session.trialId)
        {
            return true;
        }


        /*
         * A new trial appeared while an older trial
         * was still active.
         *
         * Save the previous data first.
         */
        if (isLogging &&
            !string.IsNullOrEmpty(
                activeLoggedTrialId) &&
            activeLoggedTrialId !=
                session.trialId &&
            entries != null &&
            entries.Count > 0)
        {
            Debug.LogWarning(
                "Experiment Logger: A new trial started " +
                "before the previous trial was closed. " +
                "Exporting the previous trial first."
            );


            ExportLogsToCsv();


            isLogging =
                false;
        }


        if (!isLogging)
        {
            BeginLoggingForCurrentSession();
        }


        return isLogging;
    }


    // =========================================================
    // START LOGGING
    // =========================================================

    public void BeginLoggingForCurrentSession()
    {
        if (!EnsureReferencesAvailable())
        {
            return;
        }


        if (!troubleshootingController.HasActiveSession())
        {
            Debug.LogWarning(
                "Experiment Logger: Cannot begin logging because " +
                "no active troubleshooting session exists."
            );

            return;
        }


        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;


        if (session == null)
        {
            return;
        }


        /*
         * Do not accidentally reset the current trial.
         */
        if (isLogging &&
            activeLoggedTrialId ==
                session.trialId)
        {
            Debug.Log(
                "Experiment Logger: Current trial is already being logged."
            );

            return;
        }


        entries.Clear();


        latestExportPath =
            "";


        loggingStartTimestampUtc =
            DateTime.UtcNow.ToString("o");


        activeLoggedTrialId =
            session.trialId;


        activeLoggedConditionName =
            experimentModeController
                .ActiveCondition
                .ToString();


        isLogging =
            true;


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.SessionStarted
            );


        entry.notes =
            "Experiment logging started automatically for current trial.";


        AddEntry(
            entry
        );


        LogConditionSelected();


        Debug.Log(
            "=== CONTEXTLENS EXPERIMENT LOGGING STARTED ==="
        );


        Debug.Log(
            "Participant: " +
            participantId
        );


        Debug.Log(
            "Condition: " +
            experimentModeController.GetConditionDisplayName(
                experimentModeController.ActiveCondition
            )
        );


        Debug.Log(
            "Trial ID: " +
            session.trialId
        );
    }


    // =========================================================
    // STOP LOGGING
    // =========================================================

    public void StopLogging()
    {
        if (!isLogging)
        {
            Debug.LogWarning(
                "Experiment Logger: Logging is not currently active."
            );

            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.SystemEvent
            );


        entry.notes =
            "Experiment logging stopped manually.";


        AddEntry(
            entry
        );


        isLogging =
            false;


        Debug.Log(
            "=== CONTEXTLENS EXPERIMENT LOGGING STOPPED ==="
        );


        Debug.Log(
            "Total log entries: " +
            entries.Count
        );
    }


    // =========================================================
    // CONDITION SELECTED
    // =========================================================

    public void LogConditionSelected()
    {
        if (!CanLog())
        {
            return;
        }


        activeLoggedConditionName =
            experimentModeController
                .ActiveCondition
                .ToString();


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.ConditionSelected
            );


        entry.notes =
            experimentModeController.GetConditionDisplayName(
                experimentModeController.ActiveCondition
            );


        AddEntry(
            entry
        );
    }


    // =========================================================
    // STEP SELECTED
    // =========================================================

    public void LogStepSelected(
        TroubleshootingSelectionResult selection)
    {
        /*
         * First real experiment decision automatically
         * starts logging.
         */
        if (!isLogging &&
            autoStartOnFirstSelectedStep)
        {
            EnsureLoggingForCurrentTrial();
        }


        /*
         * If the session changed, make sure we are logging
         * the correct new trial.
         */
        if (isLogging &&
            troubleshootingController != null &&
            troubleshootingController.HasActiveSession() &&
            troubleshootingController.CurrentSession != null &&
            activeLoggedTrialId !=
                troubleshootingController.CurrentSession.trialId)
        {
            EnsureLoggingForCurrentTrial();
        }


        if (!CanLog())
        {
            return;
        }


        if (selection == null)
        {
            return;
        }


        /*
         * The condition that actually produced the selected
         * step is authoritative.
         */
        activeLoggedConditionName =
            experimentModeController
                .ActiveCondition
                .ToString();


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.StepSelected
            );


        entry.selectedCheckId =
            selection.selectedCheckId;


        entry.selectedCheckName =
            selection.selectedDisplayName;


        entry.selectorScore =
            selection.selectedScore;


        entry.selectionReason =
            selection.selectionReason;


        TroubleshootingCandidateScore selectedCandidate =
            GetSelectedCandidate(
                selection
            );


        if (selectedCandidate != null)
        {
            entry.usefulnessScore =
                selectedCandidate.usefulnessScore;


            entry.estimatedEffortSeconds =
                selectedCandidate.estimatedEffortSeconds;


            entry.selectorScore =
                selectedCandidate.finalScore;
        }


        AddEntry(
            entry
        );
    }


    // =========================================================
    // OBSERVATION
    // =========================================================

    public void LogObservation(
        string observationKey,
        string observationValue,
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.ObservationRecorded
            );


        entry.observationKey =
            observationKey;


        entry.observationValue =
            observationValue;


        entry.notes =
            notes;


        AddEntry(
            entry
        );
    }


    // =========================================================
    // ACTION ATTEMPT
    // =========================================================

    public void LogActionAttempt(
        string actionId,
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.ActionAttempted
            );


        entry.actionId =
            actionId;


        entry.notes =
            notes;


        AddEntry(
            entry
        );
    }


    // =========================================================
    // ACTION RESULT
    // =========================================================

    public void LogActionResult(
        string actionId,
        string actionResult,
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.ActionResultObserved
            );


        entry.actionId =
            actionId;


        entry.actionResult =
            actionResult;


        entry.notes =
            notes;


        AddEntry(
            entry
        );
    }


    // =========================================================
    // VERIFICATION STARTED
    // =========================================================

    public void LogVerificationStarted(
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.VerificationStarted
            );


        entry.notes =
            notes;


        AddEntry(
            entry
        );
    }


    // =========================================================
    // VERIFICATION COMPLETED
    // =========================================================

    public void LogVerificationCompleted(
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.VerificationCompleted
            );


        entry.notes =
            notes;


        AddEntry(
            entry
        );
    }


    // =========================================================
    // SESSION COMPLETED
    // =========================================================

    public void LogSessionCompleted(
        string notes = "")
    {
        if (!CanLog())
        {
            return;
        }


        ContextLensExperimentLogEntry entry =
            CreateBaseEntry(
                ExperimentEventType.SessionCompleted
            );


        entry.notes =
            notes;


        AddEntry(
            entry
        );


        Debug.Log(
            "Experiment Logger: Session completion recorded."
        );


        if (autoExportWhenSessionCompletes)
        {
            string exportedPath =
                ExportLogsToCsv();


            if (!string.IsNullOrEmpty(
                    exportedPath))
            {
                Debug.Log(
                    "Experiment Logger: Completed trial " +
                    "was exported automatically."
                );


                if (autoStopAfterExport)
                {
                    isLogging =
                        false;


                    Debug.Log(
                        "Experiment Logger: Logging automatically " +
                        "stopped after completed-trial export."
                    );
                }
            }
        }
    }


    // =========================================================
    // CSV EXPORT
    // =========================================================

    public string ExportLogsToCsv()
    {
        if (entries == null ||
            entries.Count == 0)
        {
            Debug.LogWarning(
                "Experiment Logger: No entries exist to export."
            );

            return "";
        }


        if (!EnsureReferencesAvailable())
        {
            return "";
        }


        /*
         * Recover metadata directly from recorded events.
         */
        RecoverLoggingMetadataFromEntries();


        string exportDirectory =
            Path.Combine(
                Application.persistentDataPath,
                "ContextLensExperimentLogs"
            );


        if (!Directory.Exists(
                exportDirectory))
        {
            Directory.CreateDirectory(
                exportDirectory
            );
        }


        string conditionName =
            GetLoggedConditionName();


        string trialId =
            GetLoggedTrialId();


        string safeParticipantId =
            MakeSafeFileName(
                participantId
            );


        string safeConditionName =
            MakeSafeFileName(
                conditionName
            );


        string safeTrialId =
            MakeSafeFileName(
                trialId
            );


        string timestamp =
            DateTime.UtcNow.ToString(
                "yyyyMMdd_HHmmss",
                CultureInfo.InvariantCulture
            );


        string fileName =
            "ContextLens_" +
            safeParticipantId +
            "_" +
            safeConditionName +
            "_" +
            safeTrialId +
            "_" +
            timestamp +
            ".csv";


        string filePath =
            Path.Combine(
                exportDirectory,
                fileName
            );


        StringBuilder csv =
            new StringBuilder();


        csv.AppendLine(
            "logId," +
            "sessionId," +
            "trialId," +
            "participantId," +
            "condition," +
            "eventType," +
            "deviceId," +
            "deviceModel," +
            "activeTask," +
            "currentGoal," +
            "contextVersion," +
            "selectedCheckId," +
            "selectedCheckName," +
            "usefulnessScore," +
            "estimatedEffortSeconds," +
            "selectorScore," +
            "selectionReason," +
            "observationKey," +
            "observationValue," +
            "actionId," +
            "actionResult," +
            "verificationStatus," +
            "verificationEvidence," +
            "isResolved," +
            "timestampUtc," +
            "elapsedMilliseconds," +
            "notes"
        );


        foreach (
            ContextLensExperimentLogEntry entry
            in entries)
        {
            csv.AppendLine(
                Csv(entry.logId) + "," +
                Csv(entry.sessionId) + "," +
                Csv(entry.trialId) + "," +
                Csv(entry.participantId) + "," +
                Csv(entry.condition.ToString()) + "," +
                Csv(entry.eventType.ToString()) + "," +
                Csv(entry.deviceId) + "," +
                Csv(entry.deviceModel) + "," +
                Csv(entry.activeTask) + "," +
                Csv(entry.currentGoal) + "," +
                entry.contextVersion + "," +
                Csv(entry.selectedCheckId) + "," +
                Csv(entry.selectedCheckName) + "," +
                FloatCsv(entry.usefulnessScore) + "," +
                FloatCsv(entry.estimatedEffortSeconds) + "," +
                FloatCsv(entry.selectorScore) + "," +
                Csv(entry.selectionReason) + "," +
                Csv(entry.observationKey) + "," +
                Csv(entry.observationValue) + "," +
                Csv(entry.actionId) + "," +
                Csv(entry.actionResult) + "," +
                Csv(entry.verificationStatus.ToString()) + "," +
                Csv(entry.verificationEvidence) + "," +
                entry.isResolved.ToString() + "," +
                Csv(entry.timestampUtc) + "," +
                entry.elapsedMilliseconds.ToString(
                    "F1",
                    CultureInfo.InvariantCulture
                ) + "," +
                Csv(entry.notes)
            );
        }


        File.WriteAllText(
            filePath,
            csv.ToString()
        );


        latestExportPath =
            filePath;


        Debug.Log(
            "=== CONTEXTLENS CSV EXPORT COMPLETE ==="
        );


        Debug.Log(
            "Rows exported: " +
            entries.Count
        );


        Debug.Log(
            "Logged condition: " +
            conditionName
        );


        Debug.Log(
            "Logged trial ID: " +
            trialId
        );


        Debug.Log(
            "CSV path: " +
            filePath
        );


        return filePath;
    }


    // =========================================================
    // LOGGING VALIDATION
    // =========================================================

    private bool CanLog()
    {
        if (!isLogging)
        {
            return false;
        }


        if (!EnsureReferencesAvailable())
        {
            return false;
        }


        if (!troubleshootingController.HasActiveSession())
        {
            return false;
        }


        if (troubleshootingController.CurrentSession == null)
        {
            return false;
        }


        if (!string.IsNullOrEmpty(
                activeLoggedTrialId) &&
            troubleshootingController
                .CurrentSession
                .trialId !=
            activeLoggedTrialId)
        {
            return false;
        }


        return true;
    }


    // =========================================================
    // BASE ENTRY
    // =========================================================

    private ContextLensExperimentLogEntry CreateBaseEntry(
        ExperimentEventType eventType)
    {
        ContextLensExperimentLogEntry entry =
            new ContextLensExperimentLogEntry();


        entry.logId =
            Guid.NewGuid().ToString();


        entry.eventType =
            eventType;


        entry.participantId =
            participantId;


        entry.condition =
            experimentModeController.ActiveCondition;


        entry.timestampUtc =
            DateTime.UtcNow.ToString("o");


        if (troubleshootingController != null &&
            troubleshootingController.HasActiveSession())
        {
            TroubleshootingSessionState session =
                troubleshootingController.CurrentSession;


            entry.sessionId =
                session.sessionId;


            entry.trialId =
                session.trialId;


            entry.deviceId =
                session.selectedDeviceId;


            entry.deviceModel =
                session.selectedDeviceModel;


            entry.activeTask =
                session.activeTask;


            entry.currentGoal =
                session.currentGoal;


            entry.contextVersion =
                session.contextVersion;


            entry.verificationStatus =
                session.verificationStatus;


            entry.verificationEvidence =
                session.verificationEvidence;


            entry.isResolved =
                session.isResolved;
        }


        if (isLogging)
        {
            entry.elapsedMilliseconds =
                GetElapsedMilliseconds();
        }


        return entry;
    }


    // =========================================================
    // CORRECT ELAPSED TIME
    // =========================================================

    private double GetElapsedMilliseconds()
    {
        DateTime startTime;


        if (TryParseUtcTimestamp(
                loggingStartTimestampUtc,
                out startTime))
        {
            double elapsed =
                (
                    DateTime.UtcNow -
                    startTime.ToUniversalTime()
                )
                .TotalMilliseconds;


            if (elapsed < 0)
            {
                return 0;
            }


            return elapsed;
        }


        /*
         * Fallback: recover directly from the first
         * SessionStarted entry.
         */
        if (entries != null)
        {
            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                if (entry.eventType !=
                    ExperimentEventType.SessionStarted)
                {
                    continue;
                }


                if (TryParseUtcTimestamp(
                        entry.timestampUtc,
                        out startTime))
                {
                    loggingStartTimestampUtc =
                        entry.timestampUtc;


                    double elapsed =
                        (
                            DateTime.UtcNow -
                            startTime.ToUniversalTime()
                        )
                        .TotalMilliseconds;


                    if (elapsed < 0)
                    {
                        return 0;
                    }


                    return elapsed;
                }
            }
        }


        /*
         * Never produce a giant invalid number.
         */
        return 0;
    }


    private bool TryParseUtcTimestamp(
        string timestamp,
        out DateTime parsedTime)
    {
        parsedTime =
            DateTime.MinValue;


        if (string.IsNullOrEmpty(
                timestamp))
        {
            return false;
        }


        return DateTime.TryParse(
            timestamp,
            CultureInfo.InvariantCulture,
            DateTimeStyles.RoundtripKind,
            out parsedTime
        );
    }


    // =========================================================
    // AUTHORITATIVE LOG CONDITION
    // =========================================================

    private string GetLoggedConditionName()
    {
        /*
         * Prefer StepSelected because this is the actual
         * condition that made a troubleshooting decision.
         */
        if (entries != null)
        {
            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                if (entry.eventType ==
                    ExperimentEventType.StepSelected)
                {
                    activeLoggedConditionName =
                        entry.condition.ToString();


                    return activeLoggedConditionName;
                }
            }


            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                if (entry.eventType ==
                    ExperimentEventType.ConditionSelected)
                {
                    activeLoggedConditionName =
                        entry.condition.ToString();


                    return activeLoggedConditionName;
                }
            }
        }


        if (!string.IsNullOrEmpty(
                activeLoggedConditionName))
        {
            return activeLoggedConditionName;
        }


        if (experimentModeController != null)
        {
            return experimentModeController
                .ActiveCondition
                .ToString();
        }


        return "UnknownCondition";
    }


    // =========================================================
    // AUTHORITATIVE TRIAL ID
    // =========================================================

    private string GetLoggedTrialId()
    {
        if (entries != null)
        {
            foreach (
                ContextLensExperimentLogEntry entry
                in entries)
            {
                if (entry == null)
                {
                    continue;
                }


                if (!string.IsNullOrEmpty(
                        entry.trialId))
                {
                    activeLoggedTrialId =
                        entry.trialId;


                    return activeLoggedTrialId;
                }
            }
        }


        if (!string.IsNullOrEmpty(
                activeLoggedTrialId))
        {
            return activeLoggedTrialId;
        }


        if (troubleshootingController != null &&
            troubleshootingController.HasActiveSession() &&
            troubleshootingController.CurrentSession != null)
        {
            return troubleshootingController
                .CurrentSession
                .trialId;
        }


        return "UnknownTrial";
    }


    // =========================================================
    // SELECTED CANDIDATE
    // =========================================================

    private TroubleshootingCandidateScore
        GetSelectedCandidate(
            TroubleshootingSelectionResult selection)
    {
        if (selection == null ||
            selection.candidates == null)
        {
            return null;
        }


        foreach (
            TroubleshootingCandidateScore candidate
            in selection.candidates)
        {
            if (candidate.selected)
            {
                return candidate;
            }
        }


        return null;
    }


    // =========================================================
    // ADD ENTRY
    // =========================================================

    private void AddEntry(
        ContextLensExperimentLogEntry entry)
    {
        if (entry == null)
        {
            return;
        }


        entries.Add(
            entry
        );


        Debug.Log(
            "EXPERIMENT LOG | " +
            entry.eventType +
            " | condition=" +
            entry.condition +
            " | context=" +
            entry.contextVersion +
            " | elapsedMs=" +
            Math.Round(
                entry.elapsedMilliseconds,
                1
            )
        );
    }


    // =========================================================
    // CSV HELPERS
    // =========================================================

    private string Csv(
        string value)
    {
        if (value == null)
        {
            value = "";
        }


        value =
            value.Replace(
                "\"",
                "\"\""
            );


        return
            "\"" +
            value +
            "\"";
    }


    private string FloatCsv(
        float value)
    {
        return value.ToString(
            "0.###",
            CultureInfo.InvariantCulture
        );
    }


    private string MakeSafeFileName(
        string value)
    {
        if (string.IsNullOrEmpty(
                value))
        {
            return "Unknown";
        }


        foreach (
            char invalidCharacter
            in Path.GetInvalidFileNameChars())
        {
            value =
                value.Replace(
                    invalidCharacter,
                    '_'
                );
        }


        return value;
    }


    // =========================================================
    // DEVELOPMENT COMMANDS
    // =========================================================

    [ContextMenu(
        "DEV - Begin Experiment Logging"
    )]
    public void DevBeginExperimentLogging()
    {
        BeginLoggingForCurrentSession();
    }


    [ContextMenu(
        "DEV - Log Current Experiment Selection"
    )]
    public void DevLogCurrentExperimentSelection()
    {
        if (!CanLog())
        {
            Debug.LogWarning(
                "Experiment Logger: Start logging first."
            );

            return;
        }


        LogStepSelected(
            experimentModeController.LatestSelection
        );
    }


    [ContextMenu(
        "DEV - Stop Experiment Logging"
    )]
    public void DevStopExperimentLogging()
    {
        StopLogging();
    }


    [ContextMenu(
        "DEV - Export Logs To CSV"
    )]
    public void DevExportLogsToCsv()
    {
        ExportLogsToCsv();
    }


    [ContextMenu(
        "DEV - Print Log Summary"
    )]
    public void DevPrintLogSummary()
    {
        Debug.Log(
            "=== CONTEXTLENS EXPERIMENT LOG SUMMARY ==="
        );


        Debug.Log(
            "Entries: " +
            entries.Count
        );


        Debug.Log(
            "Logged Condition: " +
            GetLoggedConditionName()
        );


        Debug.Log(
            "Logged Trial ID: " +
            GetLoggedTrialId()
        );


        foreach (
            ContextLensExperimentLogEntry entry
            in entries)
        {
            Debug.Log(
                entry.eventType +
                " | condition=" +
                entry.condition +
                " | check=" +
                entry.selectedCheckId +
                " | context=" +
                entry.contextVersion +
                " | resolved=" +
                entry.isResolved +
                " | elapsedMs=" +
                Math.Round(
                    entry.elapsedMilliseconds,
                    1
                )
            );
        }
    }
}