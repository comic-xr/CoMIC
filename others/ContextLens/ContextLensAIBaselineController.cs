using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

public class ContextLensAIBaselineController : MonoBehaviour
{
    [Header("Required Components")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private EpsonTroubleshootingCatalogue epsonCatalogue;

    [Header("Condition A Backend")]
    [SerializeField]
    private string aiBaselineUrl =
        "https://acer-urw-addition-settlement.trycloudflare.com/ai-baseline";

    [SerializeField]
    private int requestTimeoutSeconds = 45;

    [Header("Latest AI Baseline Request")]
    [SerializeField]
    private ContextLensAIBaselineRequest latestRequest;

    [TextArea(10, 30)]
    [SerializeField]
    private string latestRequestJson = "";

    [Header("Latest AI Baseline Response")]
    [SerializeField]
    private ContextLensAIBaselineResponse latestResponse;

    [Header("Latest Valid AI Decision")]
    [SerializeField]
    private TroubleshootingSelectionResult latestSelection;

    [Header("Request State")]
    [SerializeField]
    private bool requestInProgress = false;

    /*
     * Fired only after a backend response:
     *
     * 1. returned successfully,
     * 2. passed context-version validation,
     * 3. selected a currently eligible check.
     *
     * The experiment controller will listen to this
     * event so Condition A can be logged automatically.
     */
    public event Action<TroubleshootingSelectionResult>
        DecisionAccepted;

    public ContextLensAIBaselineRequest LatestRequest
    {
        get { return latestRequest; }
    }

    public string LatestRequestJson
    {
        get { return latestRequestJson; }
    }

    public ContextLensAIBaselineResponse LatestResponse
    {
        get { return latestResponse; }
    }

    public TroubleshootingSelectionResult LatestSelection
    {
        get { return latestSelection; }
    }

    public bool RequestInProgress
    {
        get { return requestInProgress; }
    }

    private void Awake()
    {
        EnsureReferencesAvailable();
    }

    private bool EnsureReferencesAvailable()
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

        if (troubleshootingController == null)
        {
            Debug.LogError(
                "AI Baseline Controller: TroubleshootingController was not found."
            );

            return false;
        }

        if (epsonCatalogue == null)
        {
            Debug.LogError(
                "AI Baseline Controller: EpsonTroubleshootingCatalogue was not found."
            );

            return false;
        }

        return true;
    }

    public ContextLensAIBaselineRequest BuildRequestFromCurrentState()
    {
        if (!EnsureReferencesAvailable())
        {
            return null;
        }

        if (!troubleshootingController.HasActiveSession())
        {
            Debug.LogWarning(
                "AI Baseline Controller: No active troubleshooting session exists."
            );

            return null;
        }

        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;

        ContextLensAIBaselineRequest request =
            new ContextLensAIBaselineRequest();

        request.sessionId =
            session.sessionId;

        request.trialId =
            session.trialId;

        request.contextVersion =
            session.contextVersion;

        request.deviceId =
            session.selectedDeviceId;

        request.deviceModel =
            session.selectedDeviceModel;

        request.activeTask =
            session.activeTask;

        request.currentGoal =
            session.currentGoal;

        AddDocumentation(request);

        AddObservations(
            request,
            session
        );

        AddSupportedConditions(
            request,
            session
        );

        AddEligibleCandidates(
            request
        );

        latestRequest =
            request;

        latestRequestJson =
            JsonUtility.ToJson(
                latestRequest,
                true
            );

        Debug.Log(
            "=== CONDITION A AI BASELINE REQUEST BUILT ==="
        );

        Debug.Log(
            "Device: " +
            request.deviceModel
        );

        Debug.Log(
            "Task: " +
            request.activeTask
        );

        Debug.Log(
            "Context Version: " +
            request.contextVersion
        );

        Debug.Log(
            "Documentation Items: " +
            request.documentation.Count
        );

        Debug.Log(
            "Observations: " +
            request.observations.Count
        );

        Debug.Log(
            "Supported Conditions: " +
            request.supportedConditions.Count
        );

        Debug.Log(
            "Eligible Candidates: " +
            request.eligibleCandidates.Count
        );

        return request;
    }

    private void AddDocumentation(
        ContextLensAIBaselineRequest request)
    {
        if (epsonCatalogue.Catalogue == null)
        {
            return;
        }

        HashSet<string> addedSources =
            new HashSet<string>();

        foreach (
            TroubleshootingCheckDefinition entry
            in epsonCatalogue.Catalogue)
        {
            string uniqueKey =
                entry.sourceTitle +
                "|" +
                entry.sourceSection +
                "|" +
                entry.sourceUrl;

            if (addedSources.Contains(uniqueKey))
            {
                continue;
            }

            AIBaselineDocumentationItem item =
                new AIBaselineDocumentationItem();

            item.title =
                entry.sourceTitle;

            item.section =
                entry.sourceSection;

            item.url =
                entry.sourceUrl;

            request.documentation.Add(
                item
            );

            addedSources.Add(
                uniqueKey
            );
        }
    }

    private void AddObservations(
        ContextLensAIBaselineRequest request,
        TroubleshootingSessionState session)
    {
        if (session.observations == null)
        {
            return;
        }

        foreach (
            TroubleshootingObservation observation
            in session.observations)
        {
            AIBaselineObservationItem item =
                new AIBaselineObservationItem();

            item.key =
                observation.key;

            item.value =
                observation.value;

            item.sourceType =
                observation.sourceType.ToString();

            item.validity =
                observation.validity.ToString();

            item.contextVersion =
                observation.contextVersion;

            request.observations.Add(
                item
            );
        }
    }

    private void AddSupportedConditions(
        ContextLensAIBaselineRequest request,
        TroubleshootingSessionState session)
    {
        if (session.supportedConditions == null)
        {
            return;
        }

        foreach (
            SupportedConditionState condition
            in session.supportedConditions)
        {
            AIBaselineConditionItem item =
                new AIBaselineConditionItem();

            item.conditionId =
                condition.conditionId;

            item.displayName =
                condition.displayName;

            item.presence =
                condition.presence.ToString();

            request.supportedConditions.Add(
                item
            );
        }
    }

    private void AddEligibleCandidates(
        ContextLensAIBaselineRequest request)
    {
        List<TroubleshootingCheckDefinition>
            eligibleEntries =
                troubleshootingController
                    .GetEligibleCatalogueEntries();

        foreach (
            TroubleshootingCheckDefinition entry
            in eligibleEntries)
        {
            AIBaselineCandidateItem item =
                new AIBaselineCandidateItem();

            item.checkId =
                entry.checkId;

            item.stepType =
                entry.stepType.ToString();

            item.displayName =
                entry.displayName;

            item.purpose =
                entry.purpose;

            /*
             * Condition A receives measured effort,
             * but NOT adaptive selector scores.
             */
            item.estimatedEffortSeconds =
                entry.estimatedEffortSeconds;

            item.sourceTitle =
                entry.sourceTitle;

            item.sourceSection =
                entry.sourceSection;

            item.sourceUrl =
                entry.sourceUrl;

            if (entry.possibleResults != null)
            {
                foreach (
                    TroubleshootingPossibleResult result
                    in entry.possibleResults)
                {
                    string resultDescription =
                        result.resultId +
                        ": " +
                        result.displayText;

                    if (!string.IsNullOrEmpty(
                            result.affectedConditionId))
                    {
                        resultDescription +=
                            " | condition=" +
                            result.affectedConditionId +
                            " -> " +
                            result.resultingPresence;
                    }

                    item.possibleResults.Add(
                        resultDescription
                    );
                }
            }

            request.eligibleCandidates.Add(
                item
            );
        }
    }

    public void SendRequestFromCurrentState()
    {
        if (requestInProgress)
        {
            Debug.LogWarning(
                "AI Baseline Controller: A request is already in progress."
            );

            return;
        }

        ContextLensAIBaselineRequest request =
            BuildRequestFromCurrentState();

        if (request == null)
        {
            return;
        }

        if (request.eligibleCandidates == null ||
            request.eligibleCandidates.Count == 0)
        {
            Debug.LogWarning(
                "AI Baseline Controller: No eligible candidates exist."
            );

            return;
        }

        StartCoroutine(
            SendBaselineRequestCoroutine(
                request
            )
        );
    }

    private IEnumerator SendBaselineRequestCoroutine(
        ContextLensAIBaselineRequest baselineRequest)
    {
        requestInProgress = true;

        latestResponse = null;
        latestSelection = null;

        string requestJson =
            JsonUtility.ToJson(
                baselineRequest
            );

        byte[] requestBytes =
            Encoding.UTF8.GetBytes(
                requestJson
            );

        UnityWebRequest webRequest =
            new UnityWebRequest(
                aiBaselineUrl,
                UnityWebRequest.kHttpVerbPOST
            );

        webRequest.uploadHandler =
            new UploadHandlerRaw(
                requestBytes
            );

        webRequest.downloadHandler =
            new DownloadHandlerBuffer();

        webRequest.SetRequestHeader(
            "Content-Type",
            "application/json"
        );

        webRequest.timeout =
            requestTimeoutSeconds;

        Debug.Log(
            "=== CONDITION A NETWORK REQUEST STARTED ==="
        );

        Debug.Log(
            "Endpoint: " +
            aiBaselineUrl
        );

        Debug.Log(
            "Request Context Version: " +
            baselineRequest.contextVersion
        );

        yield return webRequest.SendWebRequest();

        requestInProgress = false;

        if (webRequest.result !=
            UnityWebRequest.Result.Success)
        {
            Debug.LogError(
                "Condition A network request failed."
            );

            Debug.LogError(
                "HTTP Code: " +
                webRequest.responseCode
            );

            Debug.LogError(
                "Error: " +
                webRequest.error
            );

            if (webRequest.downloadHandler != null)
            {
                Debug.LogError(
                    "Backend Response: " +
                    webRequest.downloadHandler.text
                );
            }

            webRequest.Dispose();

            yield break;
        }

        string responseJson =
            webRequest.downloadHandler.text;

        Debug.Log(
            "=== CONDITION A NETWORK RESPONSE RECEIVED ==="
        );

        Debug.Log(
            responseJson
        );

        try
        {
            latestResponse =
                JsonUtility.FromJson<ContextLensAIBaselineResponse>(
                    responseJson
                );
        }
        catch (Exception exception)
        {
            Debug.LogError(
                "AI Baseline Controller: Could not parse backend response."
            );

            Debug.LogError(
                exception.Message
            );

            webRequest.Dispose();

            yield break;
        }

        webRequest.Dispose();

        if (latestResponse == null)
        {
            Debug.LogError(
                "AI Baseline Controller: Backend response was empty."
            );

            yield break;
        }

        if (!latestResponse.success)
        {
            Debug.LogError(
                "AI Baseline Controller: Backend reported failure."
            );

            Debug.LogError(
                latestResponse.errorMessage
            );

            yield break;
        }

        if (!IsResponseValidForCurrentState(
                latestResponse))
        {
            Debug.LogWarning(
                "AI Baseline Controller: Response rejected by Unity validation."
            );

            yield break;
        }

        latestSelection =
            ConvertResponseToSelectionResult(
                latestResponse
            );

        Debug.Log(
            "=== CONDITION A VALID DECISION ACCEPTED ==="
        );

        Debug.Log(
            "Selected Check: " +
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

        Debug.Log(
            "Request ID: " +
            latestResponse.requestId
        );

        /*
         * Notify the experiment-mode controller that
         * Condition A now has a real accepted decision.
         */
        DecisionAccepted?.Invoke(
            latestSelection
        );
    }

    private TroubleshootingSelectionResult
        ConvertResponseToSelectionResult(
            ContextLensAIBaselineResponse response)
    {
        TroubleshootingSelectionResult result =
            new TroubleshootingSelectionResult();

        result.selectedCheckId =
            response.selectedCheckId;

        result.selectedDisplayName =
            response.selectedDisplayName;

        /*
         * Condition A does not use the adaptive
         * ContextLens selector score.
         */
        result.selectedScore =
            0f;

        result.selectionReason =
            response.reasoning;

        result.contextVersion =
            response.contextVersion;

        result.timestampUtc =
            DateTime.UtcNow.ToString("o");

        return result;
    }

    public bool IsResponseValidForCurrentState(
        ContextLensAIBaselineResponse response)
    {
        if (response == null)
        {
            return false;
        }

        if (!response.success)
        {
            return false;
        }

        if (!troubleshootingController.HasActiveSession())
        {
            return false;
        }

        TroubleshootingSessionState session =
            troubleshootingController.CurrentSession;

        /*
         * Reject stale responses.
         */
        if (response.contextVersion !=
            session.contextVersion)
        {
            Debug.LogWarning(
                "AI Baseline Controller: Stale AI response rejected. " +
                "Response context=" +
                response.contextVersion +
                ", current context=" +
                session.contextVersion
            );

            return false;
        }

        /*
         * AI may only select a currently eligible entry.
         */
        List<TroubleshootingCheckDefinition>
            eligibleEntries =
                troubleshootingController
                    .GetEligibleCatalogueEntries();

        foreach (
            TroubleshootingCheckDefinition entry
            in eligibleEntries)
        {
            if (entry.checkId ==
                response.selectedCheckId)
            {
                return true;
            }
        }

        Debug.LogWarning(
            "AI Baseline Controller: AI returned a check that is not currently eligible: " +
            response.selectedCheckId
        );

        return false;
    }

    [ContextMenu(
        "DEV - Build AI Baseline Request"
    )]
    public void DevBuildAIBaselineRequest()
    {
        BuildRequestFromCurrentState();
    }

    [ContextMenu(
        "DEV - Print AI Baseline Request JSON"
    )]
    public void DevPrintAIBaselineRequestJson()
    {
        if (latestRequest == null)
        {
            BuildRequestFromCurrentState();
        }

        if (latestRequest == null)
        {
            return;
        }

        Debug.Log(
            "=== CONDITION A REQUEST JSON ==="
        );

        Debug.Log(
            latestRequestJson
        );
    }

    [ContextMenu(
        "DEV - Send AI Baseline Request"
    )]
    public void DevSendAIBaselineRequest()
    {
        SendRequestFromCurrentState();
    }
}