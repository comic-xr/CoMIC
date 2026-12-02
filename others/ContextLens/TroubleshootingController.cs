using System;
using System.Collections.Generic;
using UnityEngine;

public class TroubleshootingController : MonoBehaviour
{
    // =========================================================
    // CURRENT SESSION
    // =========================================================

    [Header("Current Troubleshooting Session")]
    [SerializeField]
    private TroubleshootingSessionState currentSession;


    // =========================================================
    // KNOWLEDGE SOURCES
    // =========================================================

    [Header("Knowledge Sources")]

    [SerializeField]
    private ContextLensKnowledgeRouter knowledgeRouter;

    [SerializeField]
    private EpsonTroubleshootingCatalogue epsonCatalogue;


    // =========================================================
    // EXPERIMENT LOGGING
    // =========================================================

    [Header("Experiment Logging")]
    [SerializeField]
    private ContextLensExperimentLogger experimentLogger;


    // =========================================================
    // DEVELOPMENT / LEGACY MODE
    // =========================================================

    [Header("Development / Legacy Test")]

    [SerializeField]
    private bool startTestSessionOnPlay = false;

    [Tooltip(
        "Leave OFF for the real ContextLens scan-first app. " +
        "Enable only for the old Epson regression benchmark."
    )]
    [SerializeField]
    private bool allowLegacyEpsonAutoStart = false;


    // =========================================================
    // PUBLIC ACCESS
    // =========================================================

    public TroubleshootingSessionState CurrentSession
    {
        get { return currentSession; }
    }


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        /*
         * Always clear stale serialized development state
         * when running the real scan-first application.
         */

        if (!allowLegacyEpsonAutoStart)
        {
            currentSession = null;
        }


        EnsureReferencesAvailable();
    }


    private void Start()
    {
        if (
            startTestSessionOnPlay &&
            allowLegacyEpsonAutoStart
        )
        {
            StartEpsonTestSession();
        }
    }


    // =========================================================
    // REFERENCES
    // =========================================================

    private void EnsureReferencesAvailable()
    {
        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                GetComponent<ContextLensKnowledgeRouter>();
        }


        if (epsonCatalogue == null)
        {
            epsonCatalogue =
                GetComponent<EpsonTroubleshootingCatalogue>();
        }


        if (experimentLogger == null)
        {
            experimentLogger =
                GetComponent<ContextLensExperimentLogger>();
        }
    }


    private void EnsureExperimentLoggerAvailable()
    {
        if (experimentLogger == null)
        {
            experimentLogger =
                GetComponent<ContextLensExperimentLogger>();
        }
    }


    private void EnsureKnowledgeRouterAvailable()
    {
        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                GetComponent<ContextLensKnowledgeRouter>();
        }
    }


    // =========================================================
    // SESSION STATUS
    // =========================================================

    public bool HasActiveSession()
    {
        return currentSession != null;
    }


    public void ClearCurrentSession()
    {
        currentSession = null;


        Debug.Log(
            "ContextLens Controller: Current session cleared."
        );
    }


    // =========================================================
    // SCAN-FIRST SESSION
    // =========================================================

    public void StartSessionFromDetectedDevice(
        string deviceId,
        string deviceModel,
        string userProblem,
        string goal = "")
    {
        currentSession =
            new TroubleshootingSessionState();


        currentSession.sessionId =
            Guid.NewGuid().ToString();


        currentSession.trialId =
            Guid.NewGuid().ToString();


        currentSession.selectedDeviceId =
            string.IsNullOrWhiteSpace(deviceId)
                ? "unknown_device"
                : deviceId.Trim();


        currentSession.selectedDeviceModel =
            string.IsNullOrWhiteSpace(deviceModel)
                ? "Unknown device"
                : deviceModel.Trim();


        currentSession.activeTask =
            string.IsNullOrWhiteSpace(userProblem)
                ? "Troubleshoot selected device"
                : userProblem.Trim();


        currentSession.currentGoal =
            string.IsNullOrWhiteSpace(goal)
                ? BuildGoalFromProblem(
                    currentSession.selectedDeviceModel,
                    currentSession.activeTask
                )
                : goal.Trim();


        currentSession.verificationToken =
            GenerateVerificationToken();


        currentSession.contextVersion =
            1;


        currentSession.activeRequestId =
            "";


        currentSession.printAttemptId =
            "";


        currentSession.verificationStatus =
            VerificationStatus.NotStarted;


        currentSession.verificationEvidence =
            "";


        currentSession.isResolved =
            false;


        EnsureSessionCollections();


        // -----------------------------------------------------
        // INITIAL SESSION EVIDENCE
        // -----------------------------------------------------

        AddObservationInternal(
            "device_identified",
            "true",
            EvidenceSourceType.System,
            "scan_device_identification",
            ObservationValidity.Current,
            false
        );


        AddObservationInternal(
            "detected_device_model",
            currentSession.selectedDeviceModel,
            EvidenceSourceType.Image,
            "scan_device_identification",
            ObservationValidity.Current,
            false
        );


        AddObservationInternal(
            "user_problem",
            currentSession.activeTask,
            EvidenceSourceType.User,
            "initial_problem_input",
            ObservationValidity.Current,
            false
        );


        Debug.Log(
            "=== CONTEXTLENS SCAN-FIRST SESSION STARTED ==="
        );


        Debug.Log(
            "Device: " +
            currentSession.selectedDeviceModel
        );


        Debug.Log(
            "Problem: " +
            currentSession.activeTask
        );


        Debug.Log(
            "Goal: " +
            currentSession.currentGoal
        );


        Debug.Log(
            "Trial ID: " +
            currentSession.trialId
        );


        LogCurrentState();
    }


    private string BuildGoalFromProblem(
        string deviceModel,
        string userProblem)
    {
        if (
            string.IsNullOrWhiteSpace(
                userProblem
            )
        )
        {
            return
                "Restore the selected device to the user's intended working state.";
        }


        return
            "Resolve the reported problem on " +
            deviceModel +
            ": " +
            userProblem;
    }


    // =========================================================
    // SESSION COLLECTIONS
    // =========================================================

    private void EnsureSessionCollections()
    {
        if (currentSession == null)
        {
            return;
        }


        if (currentSession.documentation == null)
        {
            currentSession.documentation =
                new List<DocumentationReference>();
        }


        if (currentSession.observations == null)
        {
            currentSession.observations =
                new List<TroubleshootingObservation>();
        }


        if (currentSession.attemptedActions == null)
        {
            currentSession.attemptedActions =
                new List<TroubleshootingActionRecord>();
        }


        if (currentSession.supportedConditions == null)
        {
            currentSession.supportedConditions =
                new List<SupportedConditionState>();
        }


        if (
            currentSession.remainingSupportedConditions ==
            null
        )
        {
            currentSession.remainingSupportedConditions =
                new List<string>();
        }
    }


    // =========================================================
    // KNOWLEDGE PROVIDER INTEGRATION
    // =========================================================

    public void RegisterSupportedCondition(
        string conditionId,
        string displayName)
    {
        if (
            !HasActiveSession() ||
            string.IsNullOrWhiteSpace(conditionId)
        )
        {
            return;
        }


        EnsureSessionCollections();


        if (
            FindCondition(conditionId) !=
            null
        )
        {
            return;
        }


        AddSupportedCondition(
            conditionId.Trim(),

            string.IsNullOrWhiteSpace(
                displayName
            )
                ? conditionId.Trim()
                : displayName.Trim()
        );


        UpdateRemainingSupportedConditions();


        Debug.Log(
            "ContextLens Controller: Registered condition " +
            conditionId
        );
    }


    public void SetCurrentGoal(
        string goal)
    {
        if (
            !HasActiveSession() ||
            string.IsNullOrWhiteSpace(goal)
        )
        {
            return;
        }


        currentSession.contextVersion++;


        currentSession.currentGoal =
            goal.Trim();


        Debug.Log(
            "ContextLens Controller: Goal refined to: " +
            currentSession.currentGoal
        );
    }


    // =========================================================
    // ACTIVE KNOWLEDGE
    // =========================================================

    /*
     * THIS IS THE IMPORTANT GENERALIZATION.
     *
     * The adaptive selector already asks the controller for
     * eligible catalogue entries.
     *
     * The controller now decides which knowledge source is active.
     *
     * Home theater:
     *     ContextLensKnowledgeRouter
     *
     * Legacy Epson:
     *     EpsonTroubleshootingCatalogue
     *
     * Later:
     *     Pre-indexed corpus
     *     Live retrieval
     *
     * can be routed through this same method.
     */
    public List<TroubleshootingCheckDefinition>
        GetActiveCatalogueEntries()
    {
        EnsureKnowledgeRouterAvailable();


        // -----------------------------------------------------
        // CURATED HOME THEATER
        // -----------------------------------------------------

        if (
            knowledgeRouter != null &&
            knowledgeRouter.ActiveKnowledgeMode ==
                ContextLensKnowledgeMode.CuratedHomeTheater
        )
        {
            List<TroubleshootingCheckDefinition>
                activeHomeTheaterEntries =
                    knowledgeRouter.GetActiveKnowledgeEntries();


            if (
                activeHomeTheaterEntries != null
            )
            {
                return
                    activeHomeTheaterEntries;
            }
        }


        // -----------------------------------------------------
        // LEGACY EPSON FALLBACK
        // -----------------------------------------------------

        if (
            IsLegacyEpsonSession() &&
            epsonCatalogue != null &&
            epsonCatalogue.Catalogue != null
        )
        {
            return
                new List<TroubleshootingCheckDefinition>(
                    epsonCatalogue.Catalogue
                );
        }


        // -----------------------------------------------------
        // NO KNOWLEDGE YET
        // -----------------------------------------------------

        return
            new List<TroubleshootingCheckDefinition>();
    }


    private bool IsLegacyEpsonSession()
    {
        if (!HasActiveSession())
        {
            return false;
        }


        string id =
            currentSession.selectedDeviceId ?? "";


        string model =
            currentSession.selectedDeviceModel ?? "";


        return
            id.ToLowerInvariant().Contains(
                "epson"
            ) ||
            model.ToLowerInvariant().Contains(
                "epson"
            );
    }


    // =========================================================
    // GENERIC FUNCTIONAL VERIFICATION
    // =========================================================

    public void RecordGoalVerification(
        bool success,
        string evidenceReference,
        string verificationDescription)
    {
        if (!HasActiveSession())
        {
            return;
        }


        /*
         * CONTROLLER NOVELTY:
         *
         * An action being performed is not enough.
         *
         * Known tracked fault conditions must be resolved
         * before final goal verification can succeed.
         */

        if (
            currentSession.remainingSupportedConditions !=
                null &&
            currentSession.remainingSupportedConditions.Count >
                0
        )
        {
            Debug.LogWarning(
                "Goal verification rejected because supported conditions remain unresolved."
            );


            return;
        }


        currentSession.contextVersion++;


        currentSession.verificationEvidence =
            evidenceReference ?? "";


        currentSession.verificationStatus =
            success
                ? VerificationStatus.VerifiedSuccess
                : VerificationStatus.VerifiedFailure;


        currentSession.isResolved =
            success;


        EnsureExperimentLoggerAvailable();


        if (
            experimentLogger != null &&
            experimentLogger.IsLogging
        )
        {
            experimentLogger.LogVerificationCompleted(
                "Evidence=" +
                currentSession.verificationEvidence +
                "; description=" +
                verificationDescription +
                "; result=" +
                currentSession.verificationStatus
            );


            if (success)
            {
                experimentLogger.LogSessionCompleted(
                    "Original troubleshooting goal verified. " +
                    verificationDescription
                );
            }
        }


        Debug.Log(
            "ContextLens Goal Verification: " +
            currentSession.verificationStatus +
            " | " +
            verificationDescription
        );
    }


    // =========================================================
    // LEGACY EPSON BENCHMARK
    // =========================================================

    public void StartEpsonTestSession()
    {
        StartSessionFromDetectedDevice(
            "epson_et3850",
            "Epson ET-3850",
            "Troubleshoot computer printing",
            "The current test document physically prints from the Epson ET-3850."
        );


        RegisterSupportedCondition(
            "paper_missing",
            "Paper cassette is empty"
        );


        RegisterSupportedCondition(
            "wrong_destination",
            "Test document is directed to the wrong output destination"
        );


        RecordObservation(
            "printer_accessible",
            "true",
            EvidenceSourceType.System,
            "controlled_demo_setup",
            ObservationValidity.Current
        );


        RecordObservation(
            "current_document_available",
            "true",
            EvidenceSourceType.System,
            "controlled_demo_setup",
            ObservationValidity.Current
        );


        Debug.Log(
            "ContextLens Controller: Legacy Epson benchmark initialized."
        );


        LogCurrentState();
    }


    // =========================================================
    // VERIFICATION TOKEN
    // =========================================================

    private string GenerateVerificationToken()
    {
        string shortId =
            Guid.NewGuid()
                .ToString("N")
                .Substring(0, 4)
                .ToUpper();


        return
            "CL-" +
            shortId;
    }


    // =========================================================
    // CONDITIONS
    // =========================================================

    private void AddSupportedCondition(
        string conditionId,
        string displayName)
    {
        SupportedConditionState condition =
            new SupportedConditionState();


        condition.conditionId =
            conditionId;


        condition.displayName =
            displayName;


        condition.presence =
            ConditionPresence.Unknown;


        condition.evidenceReference =
            "";


        condition.lastUpdatedContextVersion =
            currentSession.contextVersion;


        condition.lastUpdatedUtc =
            DateTime.UtcNow.ToString("o");


        currentSession.supportedConditions.Add(
            condition
        );
    }


    public void SetConditionPresence(
        string conditionId,
        ConditionPresence presence,
        string evidenceReference)
    {
        if (!HasActiveSession())
        {
            return;
        }


        SupportedConditionState condition =
            FindCondition(
                conditionId
            );


        if (condition == null)
        {
            Debug.LogWarning(
                "Unknown supported condition: " +
                conditionId
            );


            return;
        }


        currentSession.contextVersion++;


        condition.presence =
            presence;


        condition.evidenceReference =
            evidenceReference;


        condition.lastUpdatedContextVersion =
            currentSession.contextVersion;


        condition.lastUpdatedUtc =
            DateTime.UtcNow.ToString("o");


        Debug.Log(
            conditionId +
            " updated to " +
            presence
        );


        UpdateRemainingSupportedConditions();
    }


    // =========================================================
    // OBSERVATIONS
    // =========================================================

    public void RecordObservation(
        string key,
        string value,
        EvidenceSourceType sourceType,
        string evidenceReference,
        ObservationValidity validity =
            ObservationValidity.Current)
    {
        if (!HasActiveSession())
        {
            Debug.LogWarning(
                "Cannot record observation because no troubleshooting session is active."
            );


            return;
        }


        currentSession.contextVersion++;


        AddObservationInternal(
            key,
            value,
            sourceType,
            evidenceReference,
            validity,
            false
        );


        EnsureExperimentLoggerAvailable();


        if (
            experimentLogger != null &&
            experimentLogger.IsLogging
        )
        {
            experimentLogger.LogObservation(
                key,
                value,
                "Evidence=" +
                evidenceReference +
                "; validity=" +
                validity
            );
        }
    }


    private void AddObservationInternal(
        string key,
        string value,
        EvidenceSourceType sourceType,
        string evidenceReference,
        ObservationValidity validity,
        bool incrementContext)
    {
        if (incrementContext)
        {
            currentSession.contextVersion++;
        }


        TroubleshootingObservation observation =
            new TroubleshootingObservation();


        observation.observationId =
            Guid.NewGuid().ToString();


        observation.key =
            key;


        observation.value =
            value;


        observation.sourceType =
            sourceType;


        observation.evidenceReference =
            evidenceReference;


        observation.validity =
            validity;


        observation.contextVersion =
            currentSession.contextVersion;


        observation.timestampUtc =
            DateTime.UtcNow.ToString("o");


        currentSession.observations.Add(
            observation
        );
    }


    // =========================================================
    // ACTION TRACKING
    // =========================================================

    public void RecordActionAttempt(
        string actionId,
        string actionLabel)
    {
        if (!HasActiveSession())
        {
            return;
        }


        currentSession.contextVersion++;


        TroubleshootingActionRecord action =
            FindAction(
                actionId
            );


        if (action == null)
        {
            action =
                new TroubleshootingActionRecord();


            action.actionId =
                actionId;


            action.actionLabel =
                actionLabel;


            currentSession.attemptedActions.Add(
                action
            );
        }


        action.actionAttempted =
            true;


        action.attemptedAtUtc =
            DateTime.UtcNow.ToString("o");


        action.resultStatus =
            ActionResultStatus.NotObserved;


        Debug.Log(
            "Action attempted: " +
            actionId
        );


        EnsureExperimentLoggerAvailable();


        if (
            experimentLogger != null &&
            experimentLogger.IsLogging
        )
        {
            experimentLogger.LogActionAttempt(
                actionId,
                actionLabel
            );
        }
    }


    public void RecordActionResult(
        string actionId,
        ActionResultStatus resultStatus,
        string resultEvidence,
        string affectedConditionId,
        ConditionPresence resultingPresence)
    {
        if (!HasActiveSession())
        {
            return;
        }


        currentSession.contextVersion++;


        TroubleshootingActionRecord action =
            FindAction(
                actionId
            );


        if (action == null)
        {
            Debug.LogWarning(
                "Cannot record result because action was not previously attempted: " +
                actionId
            );


            return;
        }


        action.resultStatus =
            resultStatus;


        action.resultDescription =
            resultStatus.ToString();


        action.resultEvidenceReference =
            resultEvidence;


        action.resultObservedAtUtc =
            DateTime.UtcNow.ToString("o");


        if (
            !string.IsNullOrEmpty(
                affectedConditionId
            )
        )
        {
            SetConditionPresence(
                affectedConditionId,
                resultingPresence,
                resultEvidence
            );
        }


        EnsureExperimentLoggerAvailable();


        if (
            experimentLogger != null &&
            experimentLogger.IsLogging
        )
        {
            experimentLogger.LogActionResult(
                actionId,
                resultStatus.ToString(),
                "Evidence=" +
                resultEvidence +
                "; resultingCondition=" +
                affectedConditionId +
                "; resultingPresence=" +
                resultingPresence
            );
        }


        Debug.Log(
            "Action result observed: " +
            actionId +
            " = " +
            resultStatus
        );
    }


    // =========================================================
    // ELIGIBILITY
    // =========================================================

    public CheckEligibility GetCheckEligibility(
        TroubleshootingCheckDefinition entry)
    {
        if (
            !HasActiveSession() ||
            entry == null
        )
        {
            return
                CheckEligibility.Ineligible;
        }


        // =====================================================
        // LEGACY EPSON RULES
        // =====================================================

        if (IsLegacyEpsonSession())
        {
            CheckEligibility legacyResult =
                GetLegacyEpsonEligibility(
                    entry
                );


            if (
                legacyResult !=
                CheckEligibility.Ineligible
            )
            {
                return
                    legacyResult;
            }
        }


        // =====================================================
        // GENERIC PREREQUISITES
        // =====================================================

        if (entry.prerequisites != null)
        {
            foreach (
                string prerequisite
                in entry.prerequisites
            )
            {
                if (
                    !IsPrerequisiteSatisfied(
                        prerequisite
                    )
                )
                {
                    return
                        CheckEligibility.MissingPrerequisite;
                }
            }
        }


        // =====================================================
        // GENERIC CONDITION-AWARE ELIGIBILITY
        // =====================================================

        string affectedConditionId =
            GetAffectedConditionId(
                entry
            );


        SupportedConditionState affectedCondition =
            string.IsNullOrEmpty(
                affectedConditionId
            )
                ? null
                : FindCondition(
                    affectedConditionId
                );


        // -----------------------------------------------------
        // DIAGNOSTIC CHECK
        // -----------------------------------------------------

        if (
            entry.stepType ==
            TroubleshootingStepType.DiagnosticCheck
        )
        {
            /*
             * If the diagnostic check exists to determine
             * one tracked condition, it is useful only while
             * that condition is UNKNOWN.
             */

            if (affectedCondition != null)
            {
                if (
                    affectedCondition.presence ==
                    ConditionPresence.Unknown
                )
                {
                    return
                        CheckEligibility.Eligible;
                }


                return
                    CheckEligibility.AlreadyKnown;
            }


            return
                CheckEligibility.Eligible;
        }


        // -----------------------------------------------------
        // CORRECTIVE ACTION
        // -----------------------------------------------------

        if (
            entry.stepType ==
            TroubleshootingStepType.CorrectiveAction
        )
        {
            if (affectedCondition != null)
            {
                if (
                    affectedCondition.presence ==
                    ConditionPresence.Present
                )
                {
                    return
                        CheckEligibility.Eligible;
                }


                if (
                    affectedCondition.presence ==
                    ConditionPresence.Absent
                )
                {
                    return
                        CheckEligibility.AlreadyKnown;
                }


                /*
                 * We have not established that this fault
                 * exists yet.
                 *
                 * Therefore ContextLens must not jump directly
                 * to the corrective action.
                 */
                return
                    CheckEligibility.MissingPrerequisite;
            }


            return
                CheckEligibility.Eligible;
        }


        // -----------------------------------------------------
        // FUNCTIONAL VERIFICATION
        // -----------------------------------------------------

        if (
            entry.stepType ==
            TroubleshootingStepType.FunctionalVerification
        )
        {
            if (
                AreAllSupportedConditionsAbsent()
            )
            {
                return
                    CheckEligibility.Eligible;
            }


            return
                CheckEligibility.MissingPrerequisite;
        }


        return
            CheckEligibility.Eligible;
    }


    // =========================================================
    // LEGACY EPSON ELIGIBILITY
    // =========================================================

    private CheckEligibility GetLegacyEpsonEligibility(
        TroubleshootingCheckDefinition entry)
    {
        SupportedConditionState paper =
            FindCondition(
                "paper_missing"
            );


        SupportedConditionState destination =
            FindCondition(
                "wrong_destination"
            );


        switch (entry.checkId)
        {
            case "check_print_destination":

                if (destination == null)
                {
                    return
                        CheckEligibility.Ineligible;
                }


                return
                    destination.presence ==
                    ConditionPresence.Unknown
                        ? CheckEligibility.Eligible
                        : CheckEligibility.AlreadyKnown;


            case "check_paper_availability":

                if (paper == null)
                {
                    return
                        CheckEligibility.Ineligible;
                }


                return
                    paper.presence ==
                    ConditionPresence.Unknown
                        ? CheckEligibility.Eligible
                        : CheckEligibility.AlreadyKnown;


            case "check_printer_status":

                if (
                    paper != null &&
                    destination != null &&
                    paper.presence !=
                        ConditionPresence.Unknown &&
                    destination.presence !=
                        ConditionPresence.Unknown
                )
                {
                    return
                        CheckEligibility.AlreadyKnown;
                }


                if (
                    HasCurrentObservation(
                        "printer_status"
                    )
                )
                {
                    return
                        CheckEligibility.AlreadyKnown;
                }


                return
                    CheckEligibility.Eligible;


            case "action_select_epson_destination":

                if (destination == null)
                {
                    return
                        CheckEligibility.Ineligible;
                }


                if (
                    destination.presence ==
                    ConditionPresence.Present
                )
                {
                    return
                        CheckEligibility.Eligible;
                }


                if (
                    destination.presence ==
                    ConditionPresence.Absent
                )
                {
                    return
                        CheckEligibility.AlreadyKnown;
                }


                return
                    CheckEligibility.MissingPrerequisite;


            case "action_load_paper":

                if (paper == null)
                {
                    return
                        CheckEligibility.Ineligible;
                }


                if (
                    paper.presence ==
                    ConditionPresence.Present
                )
                {
                    return
                        CheckEligibility.Eligible;
                }


                if (
                    paper.presence ==
                    ConditionPresence.Absent
                )
                {
                    return
                        CheckEligibility.AlreadyKnown;
                }


                return
                    CheckEligibility.MissingPrerequisite;


            case "verify_current_printed_output":

                if (
                    paper != null &&
                    destination != null &&
                    paper.presence ==
                        ConditionPresence.Absent &&
                    destination.presence ==
                        ConditionPresence.Absent
                )
                {
                    return
                        CheckEligibility.Eligible;
                }


                return
                    CheckEligibility.MissingPrerequisite;
        }


        return
            CheckEligibility.Ineligible;
    }


    // =========================================================
    // ELIGIBLE ACTIVE CATALOGUE
    // =========================================================

    public List<TroubleshootingCheckDefinition>
        GetEligibleCatalogueEntries()
    {
        List<TroubleshootingCheckDefinition>
            eligible =
                new List<TroubleshootingCheckDefinition>();


        List<TroubleshootingCheckDefinition>
            activeEntries =
                GetActiveCatalogueEntries();


        foreach (
            TroubleshootingCheckDefinition entry
            in activeEntries
        )
        {
            if (
                GetCheckEligibility(entry) ==
                CheckEligibility.Eligible
            )
            {
                eligible.Add(
                    entry
                );
            }
        }


        return
            eligible;
    }


    // =========================================================
    // PREREQUISITES
    // =========================================================

    public bool IsPrerequisiteSatisfied(
        string prerequisite)
    {
        if (
            string.IsNullOrWhiteSpace(
                prerequisite
            )
        )
        {
            return true;
        }


        string normalized =
            prerequisite
                .Trim()
                .ToLowerInvariant();


        // -----------------------------------------------------
        // ALL CONDITIONS ABSENT
        // -----------------------------------------------------

        if (
            normalized ==
            "all_supported_conditions_absent"
        )
        {
            return
                AreAllSupportedConditionsAbsent();
        }


        // -----------------------------------------------------
        // GENERIC:
        //
        // condition_name_present
        //
        // Example:
        // listening_mode_mismatch_present
        // -----------------------------------------------------

        const string presentSuffix =
            "_present";


        if (
            normalized.EndsWith(
                presentSuffix
            )
        )
        {
            string conditionId =
                normalized.Substring(
                    0,
                    normalized.Length -
                    presentSuffix.Length
                );


            SupportedConditionState condition =
                FindCondition(
                    conditionId
                );


            if (condition != null)
            {
                return
                    condition.presence ==
                    ConditionPresence.Present;
            }
        }


        // -----------------------------------------------------
        // GENERIC:
        //
        // condition_name_absent
        //
        // Example:
        // source_not_multichannel_absent
        // -----------------------------------------------------

        const string absentSuffix =
            "_absent";


        if (
            normalized.EndsWith(
                absentSuffix
            )
        )
        {
            string conditionId =
                normalized.Substring(
                    0,
                    normalized.Length -
                    absentSuffix.Length
                );


            SupportedConditionState condition =
                FindCondition(
                    conditionId
                );


            if (condition != null)
            {
                return
                    condition.presence ==
                    ConditionPresence.Absent;
            }
        }


        // -----------------------------------------------------
        // GENERIC:
        //
        // condition_name_known
        //
        // Known means the condition has been determined:
        // Present OR Absent.
        //
        // Example:
        // source_not_multichannel_known
        // -----------------------------------------------------

        const string knownSuffix =
            "_known";


        if (
            normalized.EndsWith(
                knownSuffix
            )
        )
        {
            string conditionId =
                normalized.Substring(
                    0,
                    normalized.Length -
                    knownSuffix.Length
                );


            SupportedConditionState condition =
                FindCondition(
                    conditionId
                );


            if (condition != null)
            {
                return
                    condition.presence !=
                    ConditionPresence.Unknown;
            }
        }


        // -----------------------------------------------------
        // GENERIC:
        //
        // condition_name_unknown
        // -----------------------------------------------------

        const string unknownSuffix =
            "_unknown";


        if (
            normalized.EndsWith(
                unknownSuffix
            )
        )
        {
            string conditionId =
                normalized.Substring(
                    0,
                    normalized.Length -
                    unknownSuffix.Length
                );


            SupportedConditionState condition =
                FindCondition(
                    conditionId
                );


            if (condition != null)
            {
                return
                    condition.presence ==
                    ConditionPresence.Unknown;
            }
        }


        // -----------------------------------------------------
        // OTHERWISE:
        //
        // Treat the prerequisite as a required current
        // observation key. This preserves the existing
        // observation-based prerequisites used elsewhere.
        // -----------------------------------------------------

        return
            HasCurrentObservation(
                prerequisite
            );
    }


    private bool AreAllSupportedConditionsAbsent()
    {
        if (!HasActiveSession())
        {
            return false;
        }


        if (
            currentSession.supportedConditions ==
                null ||
            currentSession.supportedConditions.Count ==
                0
        )
        {
            return false;
        }


        foreach (
            SupportedConditionState condition
            in currentSession.supportedConditions
        )
        {
            if (
                condition.presence !=
                ConditionPresence.Absent
            )
            {
                return false;
            }
        }


        return true;
    }


    // =========================================================
    // REMAINING CONDITIONS
    // =========================================================

    private void UpdateRemainingSupportedConditions()
    {
        if (!HasActiveSession())
        {
            return;
        }


        EnsureSessionCollections();


        currentSession
            .remainingSupportedConditions
            .Clear();


        foreach (
            SupportedConditionState condition
            in currentSession.supportedConditions
        )
        {
            if (
                condition.presence !=
                ConditionPresence.Absent
            )
            {
                currentSession
                    .remainingSupportedConditions
                    .Add(
                        condition.conditionId
                    );
            }
        }


        if (
            AreAllSupportedConditionsAbsent()
        )
        {
            if (
                currentSession.verificationStatus ==
                VerificationStatus.NotStarted
            )
            {
                currentSession.verificationStatus =
                    VerificationStatus.Pending;


                EnsureExperimentLoggerAvailable();


                if (
                    experimentLogger != null &&
                    experimentLogger.IsLogging
                )
                {
                    experimentLogger.LogVerificationStarted(
                        "All tracked supported conditions are absent. " +
                        "Original functional goal still requires verification."
                    );
                }
            }
        }
        else
        {
            if (
                currentSession.verificationStatus ==
                VerificationStatus.Pending
            )
            {
                currentSession.verificationStatus =
                    VerificationStatus.NotStarted;
            }
        }
    }


    // =========================================================
    // OBSERVATION HELPERS
    // =========================================================

    public bool CurrentObservationEquals(
        string key,
        string expectedValue)
    {
        if (!HasActiveSession())
        {
            return false;
        }


        for (
            int i =
                currentSession.observations.Count - 1;
            i >= 0;
            i--
        )
        {
            TroubleshootingObservation observation =
                currentSession.observations[i];


            if (
                observation.key == key &&
                observation.validity ==
                    ObservationValidity.Current
            )
            {
                return
                    string.Equals(
                        observation.value,
                        expectedValue,
                        StringComparison.OrdinalIgnoreCase
                    );
            }
        }


        return false;
    }


    private bool HasCurrentObservation(
        string key)
    {
        if (!HasActiveSession())
        {
            return false;
        }


        for (
            int i =
                currentSession.observations.Count - 1;
            i >= 0;
            i--
        )
        {
            TroubleshootingObservation observation =
                currentSession.observations[i];


            if (
                observation.key == key &&
                observation.validity ==
                    ObservationValidity.Current
            )
            {
                return true;
            }
        }


        return false;
    }


    // =========================================================
    // CONDITION HELPERS
    // =========================================================

    public string GetAffectedConditionId(
        TroubleshootingCheckDefinition entry)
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


    public SupportedConditionState
        GetConditionState(
            string conditionId)
    {
        return
            FindCondition(
                conditionId
            );
    }


    private SupportedConditionState FindCondition(
        string conditionId)
    {
        if (
            !HasActiveSession() ||
            currentSession.supportedConditions ==
                null
        )
        {
            return null;
        }


        foreach (
            SupportedConditionState condition
            in currentSession.supportedConditions
        )
        {
            if (
                string.Equals(
                    condition.conditionId,
                    conditionId,
                    StringComparison.OrdinalIgnoreCase
                )
            )
            {
                return
                    condition;
            }
        }


        return null;
    }


    // =========================================================
    // ACTION HELPERS
    // =========================================================

    private TroubleshootingActionRecord FindAction(
        string actionId)
    {
        if (
            !HasActiveSession() ||
            currentSession.attemptedActions ==
                null
        )
        {
            return null;
        }


        foreach (
            TroubleshootingActionRecord action
            in currentSession.attemptedActions
        )
        {
            if (
                action.actionId ==
                actionId
            )
            {
                return
                    action;
            }
        }


        return null;
    }


    // =========================================================
    // LEGACY EPSON TOKEN VERIFICATION
    // =========================================================

    public void RecordFunctionalVerification(
        string observedToken,
        string evidenceReference)
    {
        if (!HasActiveSession())
        {
            return;
        }


        if (
            currentSession
                .remainingSupportedConditions
                .Count > 0
        )
        {
            Debug.LogWarning(
                "Functional verification rejected because supported conditions remain unresolved."
            );


            return;
        }


        currentSession.contextVersion++;


        currentSession.verificationEvidence =
            evidenceReference;


        bool tokenMatches =
            !string.IsNullOrEmpty(
                observedToken
            ) &&
            observedToken ==
                currentSession.verificationToken;


        if (tokenMatches)
        {
            currentSession.verificationStatus =
                VerificationStatus.VerifiedSuccess;


            currentSession.isResolved =
                true;


            Debug.Log(
                "ContextLens Verification: SUCCESS."
            );
        }
        else
        {
            currentSession.verificationStatus =
                VerificationStatus.VerifiedFailure;


            currentSession.isResolved =
                false;


            Debug.Log(
                "ContextLens Verification: FAILED."
            );
        }


        EnsureExperimentLoggerAvailable();


        if (
            experimentLogger != null &&
            experimentLogger.IsLogging
        )
        {
            experimentLogger.LogVerificationCompleted(
                "ObservedToken=" +
                observedToken +
                "; expectedToken=" +
                currentSession.verificationToken +
                "; evidence=" +
                evidenceReference +
                "; result=" +
                currentSession.verificationStatus
            );


            if (
                currentSession.isResolved
            )
            {
                experimentLogger.LogSessionCompleted(
                    "Original troubleshooting goal verified using current-trial evidence."
                );
            }
        }
    }


    // =========================================================
    // DEBUG STATE
    // =========================================================

    private void LogCurrentState()
    {
        if (!HasActiveSession())
        {
            Debug.Log(
                "ContextLens Controller: No active troubleshooting session."
            );


            return;
        }


        Debug.Log(
            "---- CURRENT CONTEXTLENS STATE ----"
        );


        Debug.Log(
            "Device = " +
            currentSession.selectedDeviceModel
        );


        Debug.Log(
            "Task = " +
            currentSession.activeTask
        );


        Debug.Log(
            "Goal = " +
            currentSession.currentGoal
        );


        if (
            currentSession.supportedConditions != null
        )
        {
            foreach (
                SupportedConditionState condition
                in currentSession.supportedConditions
            )
            {
                Debug.Log(
                    condition.conditionId +
                    " = " +
                    condition.presence
                );
            }
        }


        Debug.Log(
            "Active knowledge entries = " +
            GetActiveCatalogueEntries().Count
        );


        Debug.Log(
            "Eligible checks/actions = " +
            GetEligibleCatalogueEntries().Count
        );


        Debug.Log(
            "Remaining supported conditions = " +
            (
                currentSession
                    .remainingSupportedConditions ==
                null
                    ? 0
                    : currentSession
                        .remainingSupportedConditions
                        .Count
            )
        );


        Debug.Log(
            "Verification Status = " +
            currentSession.verificationStatus
        );


        Debug.Log(
            "Is Resolved = " +
            currentSession.isResolved
        );


        Debug.Log(
            "-----------------------------------"
        );
    }


    // =========================================================
    // DEVELOPMENT TESTS
    // =========================================================

    [ContextMenu(
        "DEV TEST - Start Scan-First Home Theater Session"
    )]
    public void DevStartScanFirstHomeTheaterSession()
    {
        StartSessionFromDetectedDevice(
            "home_theater_arcam_sony",
            "Arcam FMJ + Sony SXRD Home Theater",
            "The picture is too small and surround sound is not working.",
            "Restore full-size video and multichannel audio playback."
        );


        EnsureKnowledgeRouterAvailable();


        if (knowledgeRouter != null)
        {
            knowledgeRouter
                .LoadKnowledgeForCurrentSession();
        }


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Clear Current Session"
    )]
    public void DevClearCurrentSession()
    {
        ClearCurrentSession();
    }


    [ContextMenu(
        "DEV TEST - Start Fresh Epson Session"
    )]
    public void DevStartFreshEpsonSession()
    {
        StartEpsonTestSession();
    }


    [ContextMenu(
        "DEV TEST - Evidence Says Paper Missing"
    )]
    public void DevEvidenceSaysPaperMissing()
    {
        RecordObservation(
            "paper_available",
            "false",
            EvidenceSourceType.User,
            "dev_test_paper_inspection",
            ObservationValidity.Current
        );


        SetConditionPresence(
            "paper_missing",
            ConditionPresence.Present,
            "dev_test_paper_inspection"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Evidence Says Wrong Destination"
    )]
    public void DevEvidenceSaysWrongDestination()
    {
        RecordObservation(
            "print_destination_is_epson",
            "false",
            EvidenceSourceType.User,
            "dev_test_destination_inspection",
            ObservationValidity.Current
        );


        SetConditionPresence(
            "wrong_destination",
            ConditionPresence.Present,
            "dev_test_destination_inspection"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - User Attempted Select Epson"
    )]
    public void DevUserAttemptedSelectEpson()
    {
        RecordActionAttempt(
            "select_epson_destination",
            "Select Epson ET-3850 as the print destination"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Observe Epson Is Now Selected"
    )]
    public void DevObserveEpsonNowSelected()
    {
        RecordActionResult(
            "select_epson_destination",
            ActionResultStatus.Success,
            "dev_test_destination_observation",
            "wrong_destination",
            ConditionPresence.Absent
        );


        RecordObservation(
            "print_destination_is_epson",
            "true",
            EvidenceSourceType.User,
            "dev_test_destination_observation",
            ObservationValidity.Current
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - User Attempted Load Paper"
    )]
    public void DevUserAttemptedLoadPaper()
    {
        RecordActionAttempt(
            "load_paper",
            "Load paper into the Epson cassette"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Observe Paper Is Now Available"
    )]
    public void DevObservePaperNowAvailable()
    {
        RecordActionResult(
            "load_paper",
            ActionResultStatus.Success,
            "dev_test_paper_observation",
            "paper_missing",
            ConditionPresence.Absent
        );


        RecordObservation(
            "paper_available",
            "true",
            EvidenceSourceType.User,
            "dev_test_paper_observation",
            ObservationValidity.Current
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Verify Wrong Or Old Printed Token"
    )]
    public void DevVerifyWrongOrOldToken()
    {
        if (!HasActiveSession())
        {
            return;
        }


        RecordFunctionalVerification(
            "CL-OLD0",
            "dev_test_old_or_wrong_printed_output"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV TEST - Verify Current Printed Token"
    )]
    public void DevVerifyCurrentToken()
    {
        if (!HasActiveSession())
        {
            return;
        }


        RecordFunctionalVerification(
            currentSession.verificationToken,
            "dev_test_current_printed_output"
        );


        LogCurrentState();
    }


    [ContextMenu(
        "DEV - Log Active Catalogue Eligibility"
    )]
    public void DevLogActiveCatalogueEligibility()
    {
        Debug.Log(
            "=== CONTEXTLENS ACTIVE CATALOGUE ==="
        );


        List<TroubleshootingCheckDefinition>
            activeEntries =
                GetActiveCatalogueEntries();


        foreach (
            TroubleshootingCheckDefinition entry
            in activeEntries
        )
        {
            Debug.Log(
                entry.checkId +
                " -> " +
                GetCheckEligibility(entry)
            );
        }


        Debug.Log(
            "Active entries = " +
            activeEntries.Count
        );


        Debug.Log(
            "Eligible entries = " +
            GetEligibleCatalogueEntries().Count
        );
    }
}