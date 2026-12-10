using System;
using System.Collections.Generic;

public enum EvidenceSourceType
{
    Image,
    User,
    System,
    Documentation
}

public enum ObservationValidity
{
    Current,
    Unknown,
    Stale
}

public enum ActionResultStatus
{
    NotObserved,
    Success,
    Failure,
    Uncertain
}

public enum VerificationStatus
{
    NotStarted,
    Pending,
    VerifiedSuccess,
    VerifiedFailure,
    Uncertain
}

public enum ConditionPresence
{
    Unknown,
    Absent,
    Present
}

[Serializable]
public class DocumentationReference
{
    public string documentId;
    public string title;
    public string section;
    public string sourceUrl;
}

[Serializable]
public class TroubleshootingObservation
{
    public string observationId;
    public string key;
    public string value;

    public EvidenceSourceType sourceType;
    public string evidenceReference;

    public ObservationValidity validity;

    public int contextVersion;
    public string timestampUtc;
}

[Serializable]
public class TroubleshootingActionRecord
{
    public string actionId;
    public string actionLabel;

    public bool actionAttempted;
    public string attemptedAtUtc;

    public ActionResultStatus resultStatus;
    public string resultDescription;
    public string resultEvidenceReference;
    public string resultObservedAtUtc;
}

[Serializable]
public class SupportedConditionState
{
    public string conditionId;
    public string displayName;

    public ConditionPresence presence;

    public string evidenceReference;

    public int lastUpdatedContextVersion;
    public string lastUpdatedUtc;
}

[Serializable]
public class TroubleshootingSessionState
{
    public string sessionId;
    public string trialId;

    public string selectedDeviceId;
    public string selectedDeviceModel;

    public string activeTask;
    public string currentGoal;

    // NEW:
    // Unique visible code for this exact troubleshooting trial.
    //
    // Example:
    // CL-A72F
    //
    // Later the printed page / monitor display should contain
    // this token so old output cannot be mistaken for success.
    public string verificationToken;

    public List<DocumentationReference> documentation;

    public List<TroubleshootingObservation> observations;

    public List<TroubleshootingActionRecord> attemptedActions;

    public List<SupportedConditionState> supportedConditions;

    public List<string> remainingSupportedConditions;

    public VerificationStatus verificationStatus;

    public string verificationEvidence;

    public int contextVersion;

    public string activeRequestId;

    public string printAttemptId;

    public bool isResolved;

    public TroubleshootingSessionState()
    {
        documentation =
            new List<DocumentationReference>();

        observations =
            new List<TroubleshootingObservation>();

        attemptedActions =
            new List<TroubleshootingActionRecord>();

        supportedConditions =
            new List<SupportedConditionState>();

        remainingSupportedConditions =
            new List<string>();

        verificationStatus =
            VerificationStatus.NotStarted;

        contextVersion = 0;

        isResolved = false;
    }
}