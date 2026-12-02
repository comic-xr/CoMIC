using System;
using System.Collections.Generic;

[Serializable]
public class AIBaselineDocumentationItem
{
    public string title;
    public string section;
    public string url;
}

[Serializable]
public class AIBaselineObservationItem
{
    public string key;
    public string value;
    public string sourceType;
    public string validity;
    public int contextVersion;
}

[Serializable]
public class AIBaselineConditionItem
{
    public string conditionId;
    public string displayName;
    public string presence;
}

[Serializable]
public class AIBaselineCandidateItem
{
    public string checkId;
    public string stepType;
    public string displayName;

    public string purpose;

    public float estimatedEffortSeconds;

    public string sourceTitle;
    public string sourceSection;
    public string sourceUrl;

    public List<string> possibleResults =
        new List<string>();
}

[Serializable]
public class ContextLensAIBaselineRequest
{
    /*
     * CONDITION A — EQUALLY INFORMED AI BASELINE
     *
     * The AI receives the same troubleshooting information
     * available to the controller:
     *
     * - device
     * - task
     * - goal
     * - current observations
     * - supported-condition state
     * - manual/documentation references
     * - currently eligible troubleshooting candidates
     * - measured effort estimates
     *
     * IMPORTANT:
     * It does NOT receive the adaptive usefulness score or
     * the ContextLens final-score calculation.
     *
     * This helps keep the comparison focused on the
     * decision policy rather than unequal information.
     */

    public string sessionId;
    public string trialId;

    public int contextVersion;

    public string deviceId;
    public string deviceModel;

    public string activeTask;
    public string currentGoal;

    public List<AIBaselineDocumentationItem> documentation =
        new List<AIBaselineDocumentationItem>();

    public List<AIBaselineObservationItem> observations =
        new List<AIBaselineObservationItem>();

    public List<AIBaselineConditionItem> supportedConditions =
        new List<AIBaselineConditionItem>();

    public List<AIBaselineCandidateItem> eligibleCandidates =
        new List<AIBaselineCandidateItem>();
}

[Serializable]
public class ContextLensAIBaselineResponse
{
    /*
     * The backend AI must choose one of the supplied
     * eligible candidate check IDs.
     */

    public string selectedCheckId;

    public string selectedDisplayName;

    public string reasoning;

    /*
     * Optional short explanation that can later be shown
     * in the experiment UI.
     */
    public string userFacingInstruction;

    /*
     * Backend should return the request context version.
     * This lets us reject stale AI responses later.
     */
    public int contextVersion;

    /*
     * Unique backend request ID for robustness testing.
     */
    public string requestId;

    /*
     * True only when the backend successfully produced
     * a valid decision.
     */
    public bool success;

    public string errorMessage;
}