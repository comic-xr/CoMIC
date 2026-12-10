using System;
using UnityEngine;

public enum ContextLensExperimentCondition
{
    A_AI_Baseline,
    B_FixedOrder,
    C_Adaptive
}

public class ContextLensExperimentModeController : MonoBehaviour
{
    [Header("Active Experiment Condition")]
    [SerializeField]
    private ContextLensExperimentCondition activeCondition =
        ContextLensExperimentCondition.C_Adaptive;

    [Header("Selector References")]
    [SerializeField]
    private TroubleshootingSelector adaptiveSelector;

    [SerializeField]
    private FixedOrderTroubleshootingSelector fixedOrderSelector;

    [Header("AI Baseline")]
    [SerializeField]
    private ContextLensAIBaselineController aiBaselineController;

    [Header("Experiment Logging")]
    [SerializeField]
    private ContextLensExperimentLogger experimentLogger;

    [Header("Latest Experiment Decision")]
    [SerializeField]
    private TroubleshootingSelectionResult latestSelection;

    public ContextLensExperimentCondition ActiveCondition
    {
        get { return activeCondition; }
    }

    public TroubleshootingSelectionResult LatestSelection
    {
        get { return latestSelection; }
    }

    private void Awake()
    {
        EnsureReferencesAvailable();
    }

    private void OnEnable()
    {
        EnsureReferencesAvailable();

        if (aiBaselineController != null)
        {
            aiBaselineController.DecisionAccepted -=
                HandleAIBaselineDecisionAccepted;

            aiBaselineController.DecisionAccepted +=
                HandleAIBaselineDecisionAccepted;
        }
    }

    private void OnDisable()
    {
        if (aiBaselineController != null)
        {
            aiBaselineController.DecisionAccepted -=
                HandleAIBaselineDecisionAccepted;
        }
    }

    private bool EnsureReferencesAvailable()
    {
        if (adaptiveSelector == null)
        {
            adaptiveSelector =
                GetComponent<TroubleshootingSelector>();
        }

        if (fixedOrderSelector == null)
        {
            fixedOrderSelector =
                GetComponent<FixedOrderTroubleshootingSelector>();
        }

        if (aiBaselineController == null)
        {
            aiBaselineController =
                GetComponent<ContextLensAIBaselineController>();
        }

        if (experimentLogger == null)
        {
            experimentLogger =
                GetComponent<ContextLensExperimentLogger>();
        }

        return true;
    }

    public void SetCondition(
        ContextLensExperimentCondition condition)
    {
        activeCondition = condition;

        Debug.Log(
            "ContextLens experiment condition changed to: " +
            GetConditionDisplayName(activeCondition)
        );

        if (experimentLogger != null &&
            experimentLogger.IsLogging)
        {
            experimentLogger.LogConditionSelected();
        }
    }

    public TroubleshootingSelectionResult SelectNextStep()
    {
        EnsureReferencesAvailable();

        Debug.Log(
            "=== CONTEXTLENS EXPERIMENT MODE ==="
        );

        Debug.Log(
            "ACTIVE CONDITION: " +
            GetConditionDisplayName(activeCondition)
        );

        switch (activeCondition)
        {
            case ContextLensExperimentCondition.A_AI_Baseline:

                latestSelection =
                    StartAIBaselineDecision();

                /*
                 * Condition A is asynchronous.
                 *
                 * The real final selection will arrive later
                 * through HandleAIBaselineDecisionAccepted().
                 */
                return latestSelection;

            case ContextLensExperimentCondition.B_FixedOrder:

                if (fixedOrderSelector == null)
                {
                    latestSelection =
                        CreateFailureResult(
                            "Condition B could not run because the " +
                            "FixedOrderTroubleshootingSelector is missing."
                        );

                    break;
                }

                latestSelection =
                    fixedOrderSelector.SelectNextFixedCheck();

                break;

            case ContextLensExperimentCondition.C_Adaptive:

                if (adaptiveSelector == null)
                {
                    latestSelection =
                        CreateFailureResult(
                            "Condition C could not run because the " +
                            "TroubleshootingSelector is missing."
                        );

                    break;
                }

                latestSelection =
                    adaptiveSelector.SelectNextCheck();

                break;

            default:

                latestSelection =
                    CreateFailureResult(
                        "Unknown ContextLens experiment condition."
                    );

                break;
        }

        LogLatestDecision();

        /*
         * Conditions B and C are synchronous, so their
         * actual selection can be logged immediately.
         */
        if (experimentLogger != null &&
            experimentLogger.IsLogging &&
            latestSelection != null &&
            !string.IsNullOrEmpty(
                latestSelection.selectedCheckId))
        {
            experimentLogger.LogStepSelected(
                latestSelection
            );
        }

        return latestSelection;
    }

    private TroubleshootingSelectionResult
        StartAIBaselineDecision()
    {
        if (aiBaselineController == null)
        {
            return CreateFailureResult(
                "Condition A could not run because the " +
                "ContextLensAIBaselineController is missing."
            );
        }

        if (aiBaselineController.RequestInProgress)
        {
            TroubleshootingSelectionResult busyResult =
                new TroubleshootingSelectionResult();

            busyResult.timestampUtc =
                DateTime.UtcNow.ToString("o");

            busyResult.selectionReason =
                "Condition A already has an AI request in progress.";

            Debug.LogWarning(
                busyResult.selectionReason
            );

            return busyResult;
        }

        /*
         * Start the real Unity -> backend -> AI request.
         */
        aiBaselineController
            .SendRequestFromCurrentState();

        TroubleshootingSelectionResult pendingResult =
            new TroubleshootingSelectionResult();

        pendingResult.timestampUtc =
            DateTime.UtcNow.ToString("o");

        pendingResult.selectionReason =
            "Condition A request sent. Waiting for real AI decision.";

        Debug.Log(
            "CONDITION A REQUEST SENT."
        );

        Debug.Log(
            "Waiting for real backend AI decision..."
        );

        return pendingResult;
    }

    private void HandleAIBaselineDecisionAccepted(
        TroubleshootingSelectionResult selection)
    {
        /*
         * If the experiment condition changed while the
         * AI request was running, do not treat the delayed
         * response as the active experiment decision.
         */
        if (activeCondition !=
            ContextLensExperimentCondition.A_AI_Baseline)
        {
            Debug.LogWarning(
                "Condition A AI decision arrived after the active " +
                "experiment condition changed. Decision ignored."
            );

            return;
        }

        if (selection == null ||
            string.IsNullOrEmpty(
                selection.selectedCheckId))
        {
            Debug.LogWarning(
                "Condition A callback received no valid selected check."
            );

            return;
        }

        latestSelection =
            selection;

        Debug.Log(
            "=== CONDITION A EXPERIMENT DECISION ACCEPTED ==="
        );

        Debug.Log(
            "EXPERIMENT SELECTED: " +
            latestSelection.selectedCheckId
        );

        Debug.Log(
            "Display Name: " +
            latestSelection.selectedDisplayName
        );

        Debug.Log(
            "Reason: " +
            latestSelection.selectionReason
        );

        Debug.Log(
            "Context Version: " +
            latestSelection.contextVersion
        );

        /*
         * This is where Condition A gets the same
         * StepSelected experiment-log event as B and C.
         */
        if (experimentLogger != null &&
            experimentLogger.IsLogging)
        {
            experimentLogger.LogStepSelected(
                latestSelection
            );
        }
    }

    private TroubleshootingSelectionResult
        CreateFailureResult(string reason)
    {
        TroubleshootingSelectionResult result =
            new TroubleshootingSelectionResult();

        result.timestampUtc =
            DateTime.UtcNow.ToString("o");

        result.selectionReason =
            reason;

        Debug.LogError(reason);

        return result;
    }

    private void LogLatestDecision()
    {
        if (latestSelection == null)
        {
            Debug.LogWarning(
                "Experiment mode returned no selection result."
            );

            return;
        }

        if (!string.IsNullOrEmpty(
                latestSelection.selectedCheckId))
        {
            Debug.Log(
                "EXPERIMENT SELECTED: " +
                latestSelection.selectedCheckId
            );
        }
        else
        {
            Debug.Log(
                "EXPERIMENT RESULT: " +
                latestSelection.selectionReason
            );
        }
    }

    public string GetConditionDisplayName(
        ContextLensExperimentCondition condition)
    {
        switch (condition)
        {
            case ContextLensExperimentCondition.A_AI_Baseline:
                return "Condition A - Equally Informed AI Baseline";

            case ContextLensExperimentCondition.B_FixedOrder:
                return "Condition B - Fixed-Order Controller";

            case ContextLensExperimentCondition.C_Adaptive:
                return "Condition C - Adaptive ContextLens";

            default:
                return "Unknown Condition";
        }
    }

    [ContextMenu(
        "DEV - Set Condition A - AI Baseline"
    )]
    public void DevSetConditionA()
    {
        SetCondition(
            ContextLensExperimentCondition.A_AI_Baseline
        );
    }

    [ContextMenu(
        "DEV - Set Condition B - Fixed Order"
    )]
    public void DevSetConditionB()
    {
        SetCondition(
            ContextLensExperimentCondition.B_FixedOrder
        );
    }

    [ContextMenu(
        "DEV - Set Condition C - Adaptive"
    )]
    public void DevSetConditionC()
    {
        SetCondition(
            ContextLensExperimentCondition.C_Adaptive
        );
    }

    [ContextMenu(
        "DEV - Select Next Step Using Active Condition"
    )]
    public void DevSelectNextStepUsingActiveCondition()
    {
        SelectNextStep();
    }
}
