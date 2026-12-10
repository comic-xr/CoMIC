using System;
using System.Collections.Generic;
using UnityEngine;

public enum ContextLensKnowledgeMode
{
    None,
    CuratedHomeTheater,
    PreIndexedDocumentation,
    LiveRetrieval
}


public enum HomeTheaterScenario
{
    Unknown,

    HT0_SourceMismatch,

    HT1_PictureSizing,

    HT2_SurroundAudio,

    HT3_SignalLoss,

    HT4_ProjectorDiagnostic,

    HT5_CombinedPictureAndAudio
}


public class ContextLensKnowledgeRouter : MonoBehaviour
{
    // =========================================================
    // REQUIRED COMPONENTS
    // =========================================================

    [Header("Required Components")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private HomeTheaterTroubleshootingCatalogue
        homeTheaterCatalogue;


    // =========================================================
    // CURRENT KNOWLEDGE STATE
    // =========================================================

    [Header("Current Knowledge State")]
    [SerializeField]
    private ContextLensKnowledgeMode activeKnowledgeMode =
        ContextLensKnowledgeMode.None;

    [SerializeField]
    private HomeTheaterScenario activeHomeTheaterScenario =
        HomeTheaterScenario.Unknown;

    [SerializeField]
    private string activeKnowledgeDescription = "";

    [SerializeField]
    private int activeKnowledgeEntryCount = 0;


    // =========================================================
    // PUBLIC ACCESS
    // =========================================================

    public ContextLensKnowledgeMode ActiveKnowledgeMode
    {
        get { return activeKnowledgeMode; }
    }


    public HomeTheaterScenario ActiveHomeTheaterScenario
    {
        get { return activeHomeTheaterScenario; }
    }


    public string ActiveKnowledgeDescription
    {
        get { return activeKnowledgeDescription; }
    }


    // =========================================================
    // UNITY
    // =========================================================

    private void Awake()
    {
        FindReferences();
    }


    private void FindReferences()
    {
        if (troubleshootingController == null)
        {
            troubleshootingController =
                GetComponent<TroubleshootingController>();
        }


        if (homeTheaterCatalogue == null)
        {
            homeTheaterCatalogue =
                GetComponent<HomeTheaterTroubleshootingCatalogue>();
        }
    }


    // =========================================================
    // MAIN ENTRY POINT
    // =========================================================

    /*
     * This is called AFTER:
     *
     * 1. ContextLens scans the device.
     * 2. AI identifies the device/system.
     * 3. User types the problem they want to fix.
     * 4. TroubleshootingController creates the session.
     *
     * The router decides which knowledge source should feed
     * that session.
     */
    public void LoadKnowledgeForCurrentSession()
    {
        FindReferences();


        activeKnowledgeMode =
            ContextLensKnowledgeMode.None;

        activeHomeTheaterScenario =
            HomeTheaterScenario.Unknown;

        activeKnowledgeDescription =
            "";

        activeKnowledgeEntryCount =
            0;


        if (
            troubleshootingController == null ||
            !troubleshootingController.HasActiveSession()
        )
        {
            Debug.LogWarning(
                "ContextLens Knowledge Router: " +
                "No active troubleshooting session exists."
            );

            return;
        }


        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;


        if (IsHomeTheaterSession(session))
        {
            LoadCuratedHomeTheaterKnowledge(
                session
            );

            return;
        }


        /*
         * IMPORTANT:
         *
         * We intentionally DO NOT pretend that every other
         * device already has knowledge.
         *
         * These two paths will be implemented next:
         *
         * 1. Pre-indexed documentation retrieval
         * 2. Live search / retrieval
         */

        activeKnowledgeDescription =
            "No curated knowledge pack selected. " +
            "Pre-indexed or live retrieval is required.";

        troubleshootingController.RecordObservation(
            "knowledge_status",
            "retrieval_required",
            EvidenceSourceType.System,
            "knowledge_router",
            ObservationValidity.Current
        );


        Debug.Log(
            "ContextLens Knowledge Router: " +
            "This device requires indexed or live retrieval."
        );
    }


    // =========================================================
    // HOME THEATER DETECTION
    // =========================================================

    private bool IsHomeTheaterSession(
        TroubleshootingSessionState session)
    {
        if (session == null)
        {
            return false;
        }


        string model =
            SafeLower(
                session.selectedDeviceModel
            );


        string problem =
            SafeLower(
                session.activeTask
            );


        /*
         * We support several ways the initial vision model
         * might describe the system.
         *
         * We are NOT requiring one exact AI string.
         */

        if (
            model.Contains("arcam") ||
            model.Contains("sxrd") ||
            model.Contains("home theater") ||
            model.Contains("home theatre") ||
            model.Contains("av receiver")
        )
        {
            return true;
        }


        /*
         * If the scan identifies a projector/receiver but the
         * user problem clearly describes our home-theater task,
         * treat it as the same system.
         */

        bool looksLikeTheaterDevice =
            model.Contains("projector") ||
            model.Contains("receiver");


        bool looksLikeTheaterProblem =
            problem.Contains("surround") ||
            problem.Contains("movie") ||
            problem.Contains("fire tv") ||
            problem.Contains("firetv") ||
            problem.Contains("ps4") ||
            problem.Contains("projected") ||
            problem.Contains("no signal");


        return
            looksLikeTheaterDevice &&
            looksLikeTheaterProblem;
    }


    // =========================================================
    // LOAD CURATED HOME THEATER KNOWLEDGE
    // =========================================================

    private void LoadCuratedHomeTheaterKnowledge(
        TroubleshootingSessionState session)
    {
        if (homeTheaterCatalogue == null)
        {
            Debug.LogError(
                "ContextLens Knowledge Router: " +
                "HomeTheaterTroubleshootingCatalogue was not found."
            );

            return;
        }


        activeKnowledgeMode =
            ContextLensKnowledgeMode.CuratedHomeTheater;


        activeHomeTheaterScenario =
            DetermineHomeTheaterScenario(
                session.activeTask
            );


        RegisterScenarioConditions(
            activeHomeTheaterScenario
        );


        RefineGoalForScenario(
            activeHomeTheaterScenario
        );


        List<TroubleshootingCheckDefinition> entries =
            GetActiveKnowledgeEntries();


        activeKnowledgeEntryCount =
            entries.Count;


        activeKnowledgeDescription =
            BuildHomeTheaterKnowledgeDescription(
                activeHomeTheaterScenario,
                activeKnowledgeEntryCount
            );


        troubleshootingController.RecordObservation(
            "knowledge_mode",
            "curated_home_theater",
            EvidenceSourceType.System,
            "knowledge_router",
            ObservationValidity.Current
        );


        troubleshootingController.RecordObservation(
            "home_theater_scenario",
            activeHomeTheaterScenario.ToString(),
            EvidenceSourceType.System,
            "knowledge_router",
            ObservationValidity.Current
        );


        troubleshootingController.RecordObservation(
            "knowledge_entries_loaded",
            activeKnowledgeEntryCount.ToString(),
            EvidenceSourceType.System,
            "knowledge_router",
            ObservationValidity.Current
        );


        Debug.Log(
            "=== CONTEXTLENS KNOWLEDGE LOADED ==="
        );


        Debug.Log(
            "Mode: " +
            activeKnowledgeMode
        );


        Debug.Log(
            "Scenario: " +
            activeHomeTheaterScenario
        );


        Debug.Log(
            "Relevant catalogue entries: " +
            activeKnowledgeEntryCount
        );


        Debug.Log(
            "Description: " +
            activeKnowledgeDescription
        );
    }


    // =========================================================
    // DETERMINE HOME THEATER SCENARIO
    // =========================================================

    private HomeTheaterScenario DetermineHomeTheaterScenario(
        string userProblem)
    {
        string problem =
            SafeLower(
                userProblem
            );


        bool pictureSizingProblem =
            ContainsAny(
                problem,

                "too small",
                "small picture",
                "small image",
                "picture size",
                "image size",
                "aspect ratio",
                "zoom",
                "doesn't fill",
                "does not fill",
                "not full screen",
                "not fullscreen"
            );


        bool surroundProblem =
            ContainsAny(
                problem,

                "surround",
                "rear speaker",
                "rear speakers",
                "center speaker",
                "centre speaker",
                "multichannel",
                "multi-channel"
            );


        /*
         * HT5 MUST be checked before HT1/HT2 because the
         * hero scenario deliberately contains BOTH problems.
         */

        if (
            pictureSizingProblem &&
            surroundProblem
        )
        {
            return
                HomeTheaterScenario
                    .HT5_CombinedPictureAndAudio;
        }


        if (pictureSizingProblem)
        {
            return
                HomeTheaterScenario
                    .HT1_PictureSizing;
        }


        if (surroundProblem)
        {
            return
                HomeTheaterScenario
                    .HT2_SurroundAudio;
        }


        if (
            ContainsAny(
                problem,

                "no signal",
                "black screen",
                "picture disappeared",
                "picture disappears",
                "video disappeared",
                "video disappears",
                "lost picture",
                "lost video"
            )
        )
        {
            return
                HomeTheaterScenario
                    .HT3_SignalLoss;
        }


        if (
            ContainsAny(
                problem,

                "warning",
                "lamp",
                "cover",
                "temperature",
                "overheat",
                "overheating",
                "shut down",
                "shutdown",
                "indicator"
            )
        )
        {
            return
                HomeTheaterScenario
                    .HT4_ProjectorDiagnostic;
        }


        if (
            ContainsAny(
                problem,

                "fire tv",
                "firetv",
                "ps4",
                "wrong source",
                "wrong input",
                "switch source",
                "switch input",
                "change source",
                "change input"
            )
        )
        {
            return
                HomeTheaterScenario
                    .HT0_SourceMismatch;
        }


        /*
         * If ContextLens recognizes our curated home-theater
         * system but the wording does not match a known case,
         * we do NOT invent a scenario.
         */

        return
            HomeTheaterScenario.Unknown;
    }


    // =========================================================
    // REGISTER CONDITIONS
    // =========================================================

    private void RegisterScenarioConditions(
        HomeTheaterScenario scenario)
    {
        switch (scenario)
        {
            // -------------------------------------------------
            // HT0
            // -------------------------------------------------

            case HomeTheaterScenario.HT0_SourceMismatch:

                troubleshootingController
                    .RegisterSupportedCondition(
                        "source_mode_mismatch",
                        "Requested source does not match the active receiver source"
                    );

                break;


            // -------------------------------------------------
            // HT1
            // -------------------------------------------------

            case HomeTheaterScenario.HT1_PictureSizing:

                troubleshootingController
                    .RegisterSupportedCondition(
                        "picture_sizing_mismatch",
                        "Projected picture size or geometry is incorrect"
                    );

                break;


            // -------------------------------------------------
            // HT2
            // -------------------------------------------------

            case HomeTheaterScenario.HT2_SurroundAudio:

                RegisterSurroundConditions();

                break;


            // -------------------------------------------------
            // HT3
            // -------------------------------------------------

            case HomeTheaterScenario.HT3_SignalLoss:

                troubleshootingController
                    .RegisterSupportedCondition(
                        "projector_hardware_warning",
                        "Projector reports a hardware or protection warning"
                    );


                troubleshootingController
                    .RegisterSupportedCondition(
                        "signal_route_mismatch",
                        "Receiver is not routing the intended active video source"
                    );

                break;


            // -------------------------------------------------
            // HT4
            // -------------------------------------------------

            case HomeTheaterScenario.HT4_ProjectorDiagnostic:

                troubleshootingController
                    .RegisterSupportedCondition(
                        "projector_diagnostic_condition",
                        "Projector diagnostic indicator condition"
                    );

                break;


            // -------------------------------------------------
            // HT5
            // -------------------------------------------------

            case HomeTheaterScenario
                .HT5_CombinedPictureAndAudio:

                troubleshootingController
                    .RegisterSupportedCondition(
                        "picture_sizing_mismatch",
                        "Projected picture size or geometry is incorrect"
                    );


                RegisterSurroundConditions();

                break;


            // -------------------------------------------------
            // UNKNOWN
            // -------------------------------------------------

            default:

                Debug.LogWarning(
                    "ContextLens Knowledge Router: " +
                    "Home-theater device recognized, but the typed problem " +
                    "does not match a curated demo scenario."
                );

                break;
        }
    }


    private void RegisterSurroundConditions()
    {
        troubleshootingController
            .RegisterSupportedCondition(
                "source_not_multichannel",
                "Current source is not supplying the expected multichannel audio"
            );


        troubleshootingController
            .RegisterSupportedCondition(
                "listening_mode_mismatch",
                "Receiver listening or decoding mode does not match the desired surround playback"
            );


        troubleshootingController
            .RegisterSupportedCondition(
                "speaker_path_issue",
                "Center or surround speaker path/configuration is not functioning as expected"
            );
    }


    // =========================================================
    // GOAL REFINEMENT
    // =========================================================

    private void RefineGoalForScenario(
        HomeTheaterScenario scenario)
    {
        switch (scenario)
        {
            case HomeTheaterScenario.HT0_SourceMismatch:

                troubleshootingController.SetCurrentGoal(
                    "Display the entertainment source requested by the user."
                );

                break;


            case HomeTheaterScenario.HT1_PictureSizing:

                troubleshootingController.SetCurrentGoal(
                    "Restore the projected image to the intended full-size display geometry."
                );

                break;


            case HomeTheaterScenario.HT2_SurroundAudio:

                troubleshootingController.SetCurrentGoal(
                    "Restore and verify the intended multichannel surround playback."
                );

                break;


            case HomeTheaterScenario.HT3_SignalLoss:

                troubleshootingController.SetCurrentGoal(
                    "Restore and verify the intended video signal while preserving normal projector operation."
                );

                break;


            case HomeTheaterScenario.HT4_ProjectorDiagnostic:

                troubleshootingController.SetCurrentGoal(
                    "Safely identify and resolve the controlled projector diagnostic condition using documented evidence."
                );

                break;


            case HomeTheaterScenario
                .HT5_CombinedPictureAndAudio:

                troubleshootingController.SetCurrentGoal(
                    "Restore and verify full-size projected video and multichannel surround audio."
                );

                break;
        }
    }


    // =========================================================
    // ACTIVE KNOWLEDGE ENTRIES
    // =========================================================

    /*
     * The controller/selector will call this in the next step.
     *
     * It means the adaptive selector sees ONLY checks relevant
     * to the user's current problem, not every home-theater
     * check we have ever created.
     */
    public List<TroubleshootingCheckDefinition>
        GetActiveKnowledgeEntries()
    {
        List<TroubleshootingCheckDefinition> result =
            new List<TroubleshootingCheckDefinition>();


        if (
            activeKnowledgeMode !=
            ContextLensKnowledgeMode.CuratedHomeTheater
        )
        {
            return result;
        }


        if (
            homeTheaterCatalogue == null ||
            homeTheaterCatalogue.Catalogue == null
        )
        {
            return result;
        }


        foreach (
            TroubleshootingCheckDefinition entry
            in homeTheaterCatalogue.Catalogue
        )
        {
            if (
                ShouldIncludeHomeTheaterEntry(
                    entry,
                    activeHomeTheaterScenario
                )
            )
            {
                result.Add(
                    entry
                );
            }
        }


        return result;
    }


    // =========================================================
    // ACTIVE CHECK LOOKUP
    // =========================================================

    public TroubleshootingCheckDefinition GetActiveCheckById(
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


        List<TroubleshootingCheckDefinition> entries =
            GetActiveKnowledgeEntries();


        foreach (
            TroubleshootingCheckDefinition entry
            in entries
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
    // ENTRY FILTERING
    // =========================================================

    private bool ShouldIncludeHomeTheaterEntry(
        TroubleshootingCheckDefinition entry,
        HomeTheaterScenario scenario)
    {
        if (entry == null)
        {
            return false;
        }


        /*
         * Final functional verification belongs to every
         * supported scenario.
         */

        if (
            entry.checkId ==
            "ht_verify_original_goal"
        )
        {
            return
                scenario !=
                HomeTheaterScenario.Unknown;
        }


        string section =
            SafeLower(
                entry.sourceSection
            );


        switch (scenario)
        {
            case HomeTheaterScenario.HT0_SourceMismatch:

                return
                    section.StartsWith(
                        "ht0"
                    );


            case HomeTheaterScenario.HT1_PictureSizing:

                return
                    section.StartsWith(
                        "ht1"
                    );


            case HomeTheaterScenario.HT2_SurroundAudio:

                return
                    section.StartsWith(
                        "ht2"
                    );


            case HomeTheaterScenario.HT3_SignalLoss:

                return
                    section.StartsWith(
                        "ht3"
                    );


            case HomeTheaterScenario.HT4_ProjectorDiagnostic:

                return
                    section.StartsWith(
                        "ht4"
                    );


            case HomeTheaterScenario
                .HT5_CombinedPictureAndAudio:

                /*
                 * The hero case intentionally combines the
                 * picture-sizing knowledge from HT1 with the
                 * surround-audio knowledge from HT2.
                 */

                return
                    section.StartsWith(
                        "ht1"
                    ) ||
                    section.StartsWith(
                        "ht2"
                    );


            default:

                return false;
        }
    }


    // =========================================================
    // DESCRIPTION
    // =========================================================

    private string BuildHomeTheaterKnowledgeDescription(
        HomeTheaterScenario scenario,
        int entryCount)
    {
        return
            "Curated/reviewed home-theater benchmark loaded. " +
            "Scenario=" +
            scenario +
            "; relevant checks/actions=" +
            entryCount +
            ".";
    }


    // =========================================================
    // STRING HELPERS
    // =========================================================

    private string SafeLower(
        string value)
    {
        if (
            string.IsNullOrWhiteSpace(
                value
            )
        )
        {
            return "";
        }


        return
            value
                .Trim()
                .ToLowerInvariant();
    }


    private bool ContainsAny(
        string text,
        params string[] values)
    {
        if (
            string.IsNullOrWhiteSpace(
                text
            ) ||
            values == null
        )
        {
            return false;
        }


        foreach (
            string value
            in values
        )
        {
            if (
                !string.IsNullOrWhiteSpace(
                    value
                ) &&
                text.Contains(
                    value.ToLowerInvariant()
                )
            )
            {
                return true;
            }
        }


        return false;
    }


    // =========================================================
    // DEVELOPMENT TEST
    // =========================================================

    [ContextMenu(
        "DEV - Load Knowledge For Current Session"
    )]
    public void DevLoadKnowledge()
    {
        LoadKnowledgeForCurrentSession();
    }


    [ContextMenu(
        "DEV - Log Active Knowledge"
    )]
    public void DevLogActiveKnowledge()
    {
        Debug.Log(
            "=== CONTEXTLENS ACTIVE KNOWLEDGE ==="
        );


        Debug.Log(
            "Mode = " +
            activeKnowledgeMode
        );


        Debug.Log(
            "Home Theater Scenario = " +
            activeHomeTheaterScenario
        );


        Debug.Log(
            "Description = " +
            activeKnowledgeDescription
        );


        List<TroubleshootingCheckDefinition> entries =
            GetActiveKnowledgeEntries();


        foreach (
            TroubleshootingCheckDefinition entry
            in entries
        )
        {
            Debug.Log(
                entry.checkId +
                " | " +
                entry.displayName
            );
        }


        Debug.Log(
            "Active entries = " +
            entries.Count
        );
    }
}