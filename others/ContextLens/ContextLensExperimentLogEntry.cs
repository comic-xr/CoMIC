using System;
using UnityEngine;

public enum ExperimentEventType
{
    SessionStarted,
    ConditionSelected,
    StepSelected,
    ObservationRecorded,
    ActionAttempted,
    ActionResultObserved,
    VerificationStarted,
    VerificationCompleted,
    SessionCompleted,
    SessionFailed,
    SystemEvent
}

[Serializable]
public class ContextLensExperimentLogEntry
{
    [Header("Experiment")]
    public string logId;
    public string sessionId;
    public string trialId;
    public string participantId;

    public ContextLensExperimentCondition condition;
    public ExperimentEventType eventType;

    [Header("Device and Task")]
    public string deviceId;
    public string deviceModel;
    public string activeTask;
    public string currentGoal;

    [Header("Controller State")]
    public int contextVersion;
    public string selectedCheckId;
    public string selectedCheckName;

    public float usefulnessScore;
    public float estimatedEffortSeconds;
    public float selectorScore;

    public string selectionReason;

    [Header("Evidence / Action")]
    public string observationKey;
    public string observationValue;

    public string actionId;
    public string actionResult;

    [Header("Verification")]
    public VerificationStatus verificationStatus;
    public string verificationEvidence;
    public bool isResolved;

    [Header("Timing")]
    public string timestampUtc;

    /*
     * Milliseconds since the experiment session began.
     *
     * This will later let us calculate:
     * - total troubleshooting time
     * - time between steps
     * - response latency
     */
    public double elapsedMilliseconds;

    [Header("Optional Notes")]
    [TextArea]
    public string notes;

    public ContextLensExperimentLogEntry()
    {
        logId = Guid.NewGuid().ToString();
        timestampUtc = DateTime.UtcNow.ToString("o");

        participantId = "";
        sessionId = "";
        trialId = "";

        deviceId = "";
        deviceModel = "";
        activeTask = "";
        currentGoal = "";

        selectedCheckId = "";
        selectedCheckName = "";

        selectionReason = "";

        observationKey = "";
        observationValue = "";

        actionId = "";
        actionResult = "";

        verificationEvidence = "";

        notes = "";
    }
}