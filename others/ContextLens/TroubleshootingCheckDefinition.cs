using System;
using System.Collections.Generic;

// What kind of catalogue entry is this?
public enum TroubleshootingStepType
{
    DiagnosticCheck,
    CorrectiveAction,
    FunctionalVerification
}

// What is the current availability of this check/action?
public enum CheckEligibility
{
    Eligible,
    Ineligible,
    AlreadyKnown,
    MissingPrerequisite
}

[Serializable]
public class TroubleshootingPossibleResult
{
    // Internal value used by the controller.
    // Example:
    // "epson_selected"
    // "wrong_destination"
    // "paper_available"
    // "paper_missing"
    public string resultId;

    // Human-readable explanation.
    public string displayText;

    // Which supported condition this result affects.
    //
    // Example:
    // "wrong_destination"
    // "paper_missing"
    public string affectedConditionId;

    // How the affected condition should change
    // if this result is observed.
    public ConditionPresence resultingPresence;
}

[Serializable]
public class TroubleshootingCheckDefinition
{
    // Unique ID used by the controller.
    //
    // Example:
    // "check_print_destination"
    public string checkId;

    // What type of step is this?
    public TroubleshootingStepType stepType;

    // Human-readable title shown in the app.
    //
    // Example:
    // "Check the print destination"
    public string displayName;

    // Device this check belongs to.
    //
    // Example:
    // "epson_et3850"
    public string applicableDeviceId;

    // Task this check belongs to.
    //
    // Example:
    // "computer_printing"
    public string applicableTaskId;

    // Documentation/source information.
    public string sourceTitle;
    public string sourceSection;
    public string sourceUrl;

    // Conditions that must be true before this check can be used.
    //
    // Example:
    // "print_dialog_visible"
    public List<string> prerequisites;

    // Observations required to perform or interpret this check.
    //
    // Example:
    // "current_print_destination"
    public List<string> requiredObservations;

    // Possible results this check can produce.
    public List<TroubleshootingPossibleResult> possibleResults;

    // Estimated effort used by the future adaptive selector.
    //
    // This is NOT measured task completion time.
    // It is only a planning value.
    public float estimatedEffortSeconds;

    // Which evidence may become stale after this action/check.
    //
    // Example:
    // selecting another destination makes the old
    // print-destination observation stale.
    public List<string> invalidatesEvidenceKeys;

    // Does this step require another observation after it?
    public bool requiresFreshObservationAfter;

    // Does this step require final functional verification?
    public bool requiresFunctionalVerification;

    // Useful for AR/UI guidance.
    //
    // Example:
    // "print dialog destination field"
    // "printer paper cassette"
    public string relevantComponent;

    // Short explanation shown in "Why this check?"
    //
    // Later this should be generated from the actual
    // selector decision, not from AI-generated prose.
    public string purpose;

    public TroubleshootingCheckDefinition()
    {
        prerequisites =
            new List<string>();

        requiredObservations =
            new List<string>();

        possibleResults =
            new List<TroubleshootingPossibleResult>();

        invalidatesEvidenceKeys =
            new List<string>();

        estimatedEffortSeconds = 0f;

        requiresFreshObservationAfter = false;

        requiresFunctionalVerification = false;
    }
}