using System.Collections;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.XR.ARFoundation;
using UnityEngine.XR.ARSubsystems;

public class HomeTheaterCameraEvidenceController : MonoBehaviour
{
    // =========================================================
    // REFERENCES
    // =========================================================

    [Header("References")]
    [SerializeField]
    private ARCameraManager cameraManager;

    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;

    [SerializeField]
    private TMP_Text statusText;


    /*
     * Condition A needs its accepted AI decision directly.
     *
     * We find this automatically so you do not need another
     * Inspector reference.
     */
    private ContextLensAIBaselineController aiBaselineController;


    // =========================================================
    // BACKEND
    // =========================================================

    [Header("Backend")]
    [SerializeField]
    private string scanUrl =
        "https://coexist-proximity-pushcart.ngrok-free.dev/scan";


    // =========================================================
    // LATEST AI EVIDENCE
    // =========================================================

    [Header("Latest AI Evidence")]
    [SerializeField]
    private string latestRawDescription = "";

    [SerializeField]
    private string latestDetectedFormat = "";

    [SerializeField]
    private bool latestEvidenceAccepted = false;

    [SerializeField]
    private bool scanInProgress = false;


    // =========================================================
    // BACKEND RESPONSE MODELS
    // =========================================================

    [System.Serializable]
    public class AnalysisResult
    {
        public string objectName;
        public string category;
        public string description;
    }


    [System.Serializable]
    public class ScanResponse
    {
        public string status;
        public string message;
        public string filename;
        public AnalysisResult analysis;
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
        if (cameraManager == null)
        {
            cameraManager =
                FindFirstObjectByType<ARCameraManager>();
        }


        if (troubleshootingController == null)
        {
            troubleshootingController =
                GetComponent<TroubleshootingController>();
        }


        if (troubleshootingController == null)
        {
            troubleshootingController =
                FindFirstObjectByType<TroubleshootingController>();
        }


        if (experimentModeController == null)
        {
            experimentModeController =
                GetComponent<ContextLensExperimentModeController>();
        }


        if (experimentModeController == null)
        {
            experimentModeController =
                FindFirstObjectByType<
                    ContextLensExperimentModeController
                >();
        }


        if (aiBaselineController == null)
        {
            aiBaselineController =
                GetComponent<
                    ContextLensAIBaselineController
                >();
        }


        if (aiBaselineController == null)
        {
            aiBaselineController =
                FindFirstObjectByType<
                    ContextLensAIBaselineController
                >();
        }
    }


    // =========================================================
    // CURRENT EXPERIMENT SELECTION
    // =========================================================

    private TroubleshootingSelectionResult
        GetCurrentSelection()
    {
        FindReferences();


        if (
            experimentModeController != null &&
            experimentModeController.ActiveCondition ==
                ContextLensExperimentCondition.A_AI_Baseline
        )
        {
            if (
                aiBaselineController != null &&
                aiBaselineController.LatestSelection != null
            )
            {
                return
                    aiBaselineController.LatestSelection;
            }


            return null;
        }


        if (
            experimentModeController != null &&
            experimentModeController.LatestSelection != null
        )
        {
            return
                experimentModeController.LatestSelection;
        }


        return null;
    }


    private bool IsIncomingAudioCheckActive()
    {
        TroubleshootingSelectionResult selection =
            GetCurrentSelection();


        return
            selection != null &&
            selection.selectedCheckId ==
                "ht_check_incoming_audio_format";
    }


    // =========================================================
    // PUBLIC RECEIVER-SCAN BUTTON
    // =========================================================

    public void CaptureIncomingAudioFormatEvidence()
    {
        FindReferences();


        latestEvidenceAccepted =
            false;

        latestDetectedFormat =
            "";

        latestRawDescription =
            "";


        // -----------------------------------------------------
        // ACTIVE SESSION REQUIRED
        // -----------------------------------------------------

        if (
            troubleshootingController == null ||
            !troubleshootingController.HasActiveSession()
        )
        {
            SetStatus(
                "No active troubleshooting session."
            );


            Debug.LogWarning(
                "ContextLens Evidence: No active session."
            );


            return;
        }


        // -----------------------------------------------------
        // VERY IMPORTANT:
        //
        // Receiver scanning is ONLY valid while the current
        // selected troubleshooting step is the incoming-audio
        // diagnostic check.
        // -----------------------------------------------------

        if (!IsIncomingAudioCheckActive())
        {
            SetStatus(
                "Receiver scanning is not needed for the current check."
            );


            Debug.LogWarning(
                "ContextLens Evidence: Receiver scan rejected because " +
                "the active step is not ht_check_incoming_audio_format."
            );


            return;
        }


        // -----------------------------------------------------
        // PREVENT DOUBLE TAPS / MULTIPLE REQUESTS
        // -----------------------------------------------------

        if (scanInProgress)
        {
            SetStatus(
                "Receiver scan already in progress..."
            );


            Debug.LogWarning(
                "ContextLens Evidence: Duplicate receiver scan ignored."
            );


            return;
        }


        if (cameraManager == null)
        {
            SetStatus(
                "Camera is not available."
            );


            Debug.LogError(
                "ContextLens Evidence: ARCameraManager not found."
            );


            return;
        }


        /*
         * Capture the exact state that this image belongs to.
         *
         * When the backend responds later, these values are
         * checked again before any evidence is accepted.
         */
        string capturedSessionId =
            troubleshootingController
                .CurrentSession
                .sessionId;


        int capturedContextVersion =
            troubleshootingController
                .CurrentSession
                .contextVersion;


        string capturedCheckId =
            "ht_check_incoming_audio_format";


        scanInProgress =
            true;


        SetStatus(
            "Scanning receiver display..."
        );


        Debug.Log(
            "ContextLens Evidence: Capturing receiver display."
        );


        Debug.Log(
            "Captured Session ID: " +
            capturedSessionId
        );


        Debug.Log(
            "Captured Context Version: " +
            capturedContextVersion
        );


        CaptureCurrentCameraFrame(
            capturedSessionId,
            capturedContextVersion,
            capturedCheckId
        );
    }


    // =========================================================
    // CAMERA CAPTURE
    // =========================================================

    private void CaptureCurrentCameraFrame(
        string capturedSessionId,
        int capturedContextVersion,
        string capturedCheckId)
    {
        if (
            !cameraManager.TryAcquireLatestCpuImage(
                out XRCpuImage cpuImage
            )
        )
        {
            scanInProgress =
                false;


            SetStatus(
                "Could not capture image. Try again."
            );


            Debug.LogWarning(
                "ContextLens Evidence: Could not acquire CPU image."
            );


            return;
        }


        XRCpuImage.ConversionParams conversionParams =
            new XRCpuImage.ConversionParams(
                cpuImage,
                TextureFormat.RGB24,
                XRCpuImage.Transformation.None
            );


        cpuImage.ConvertAsync(
            conversionParams,

            (
                status,
                parameters,
                data
            ) =>
            {
                if (
                    status !=
                    XRCpuImage.AsyncConversionStatus.Ready
                )
                {
                    scanInProgress =
                        false;


                    Debug.LogError(
                        "ContextLens Evidence: Image conversion failed."
                    );


                    SetStatus(
                        "Image processing failed."
                    );


                    return;
                }


                Texture2D texture =
                    new Texture2D(
                        parameters.outputDimensions.x,
                        parameters.outputDimensions.y,
                        parameters.outputFormat,
                        false
                    );


                texture.LoadRawTextureData(
                    data
                );


                texture.Apply();


                byte[] jpgData =
                    texture.EncodeToJPG(
                        90
                    );


                Destroy(
                    texture
                );


                StartCoroutine(
                    SendEvidenceImage(
                        jpgData,
                        capturedSessionId,
                        capturedContextVersion,
                        capturedCheckId
                    )
                );
            }
        );


        cpuImage.Dispose();
    }


    // =========================================================
    // SEND TO MULTIMODAL BACKEND
    // =========================================================

    private IEnumerator SendEvidenceImage(
        byte[] jpgData,
        string capturedSessionId,
        int capturedContextVersion,
        string capturedCheckId)
    {
        SetStatus(
            "Analyzing receiver display..."
        );


        List<IMultipartFormSection> formData =
            new List<IMultipartFormSection>();


        formData.Add(
            new MultipartFormFileSection(
                "image",
                jpgData,
                "contextlens_receiver_evidence.jpg",
                "image/jpeg"
            )
        );


        using (
            UnityWebRequest request =
                UnityWebRequest.Post(
                    scanUrl,
                    formData
                )
        )
        {
            yield return
                request.SendWebRequest();


            scanInProgress =
                false;


            if (
                request.result !=
                UnityWebRequest.Result.Success
            )
            {
                Debug.LogError(
                    "ContextLens Evidence: Backend request failed: " +
                    request.error
                );


                SetStatus(
                    "Could not analyze receiver display."
                );


                yield break;
            }


            // -------------------------------------------------
            // STALE RESPONSE PROTECTION
            // -------------------------------------------------

            if (
                !IsCapturedRequestStillCurrent(
                    capturedSessionId,
                    capturedContextVersion,
                    capturedCheckId
                )
            )
            {
                latestEvidenceAccepted =
                    false;


                SetStatus(
                    "That receiver result is no longer current. " +
                    "Continue with the check shown on screen."
                );


                Debug.LogWarning(
                    "=== STALE CAMERA EVIDENCE REJECTED ==="
                );


                Debug.LogWarning(
                    "The troubleshooting state changed while " +
                    "the receiver image was being analyzed."
                );


                yield break;
            }


            string json =
                request.downloadHandler.text;


            Debug.Log(
                "=== CONTEXTLENS CAMERA EVIDENCE RESPONSE ==="
            );


            Debug.Log(
                json
            );


            ScanResponse response =
                null;


            try
            {
                response =
                    JsonUtility.FromJson<ScanResponse>(
                        json
                    );
            }
            catch (
                System.Exception exception
            )
            {
                Debug.LogError(
                    "ContextLens Evidence: Could not parse backend response."
                );


                Debug.LogError(
                    exception.Message
                );
            }


            if (
                response == null ||
                response.analysis == null
            )
            {
                SetStatus(
                    "AI could not interpret this view."
                );


                yield break;
            }


            /*
             * Check the active step one final time before
             * writing ANY troubleshooting evidence.
             */
            if (!IsIncomingAudioCheckActive())
            {
                latestEvidenceAccepted =
                    false;


                SetStatus(
                    "Receiver result ignored because the " +
                    "troubleshooting step has already changed."
                );


                Debug.LogWarning(
                    "ContextLens Evidence: Camera response ignored " +
                    "because incoming-audio check is no longer active."
                );


                yield break;
            }


            ProcessIncomingAudioEvidence(
                response.analysis,
                true
            );
        }
    }


    // =========================================================
    // STALE RESPONSE VALIDATION
    // =========================================================

    private bool IsCapturedRequestStillCurrent(
        string capturedSessionId,
        int capturedContextVersion,
        string capturedCheckId)
    {
        FindReferences();


        if (
            troubleshootingController == null ||
            !troubleshootingController.HasActiveSession() ||
            troubleshootingController.CurrentSession == null
        )
        {
            return false;
        }


        if (
            troubleshootingController
                .CurrentSession
                .sessionId !=
            capturedSessionId
        )
        {
            return false;
        }


        if (
            troubleshootingController
                .CurrentSession
                .contextVersion !=
            capturedContextVersion
        )
        {
            return false;
        }


        TroubleshootingSelectionResult currentSelection =
            GetCurrentSelection();


        if (
            currentSelection == null ||
            currentSelection.selectedCheckId !=
                capturedCheckId
        )
        {
            return false;
        }


        return true;
    }


    // =========================================================
    // PROCESS RECEIVER AUDIO EVIDENCE
    // =========================================================

    private void ProcessIncomingAudioEvidence(
        AnalysisResult analysis,
        bool advanceAfterAcceptedEvidence)
    {
        if (
            analysis == null ||
            troubleshootingController == null ||
            !troubleshootingController.HasActiveSession()
        )
        {
            return;
        }


        /*
         * Real camera evidence is only permitted when the
         * corresponding check is active.
         *
         * DEV simulations also call this same method, so they
         * receive the same protection.
         */
        if (!IsIncomingAudioCheckActive())
        {
            latestEvidenceAccepted =
                false;


            Debug.LogWarning(
                "ContextLens Evidence: Incoming-audio evidence rejected " +
                "because ht_check_incoming_audio_format is not active."
            );


            return;
        }


        string combinedDescription =
            (
                (analysis.objectName ?? "") +
                " " +
                (analysis.category ?? "") +
                " " +
                (analysis.description ?? "")
            )
            .Trim();


        latestRawDescription =
            combinedDescription;


        string lower =
            combinedDescription
                .ToLowerInvariant();


        // -----------------------------------------------------
        // SAVE RAW AI OBSERVATION ONLY AFTER VALIDATION
        // -----------------------------------------------------

        troubleshootingController.RecordObservation(
            "receiver_display_ai_description",
            combinedDescription,
            EvidenceSourceType.Image,
            "live_camera_receiver_display",
            ObservationValidity.Current
        );


        // =====================================================
        // MULTICHANNEL INPUT
        // =====================================================

        if (
            ContainsAny(
                lower,

                "dolby digital+",
                "dolby digital plus",
                "dolby digital",
                "dolby surround",
                "dts",
                "5.1",
                "7.1",
                "multi-channel",
                "multichannel"
            )
        )
        {
            latestDetectedFormat =
                DetectMultichannelLabel(
                    lower
                );


            latestEvidenceAccepted =
                true;


            troubleshootingController.RecordObservation(
                "receiver_incoming_audio_format",
                latestDetectedFormat,
                EvidenceSourceType.Image,
                "live_camera_receiver_display",
                ObservationValidity.Current
            );


            troubleshootingController.SetConditionPresence(
                "source_not_multichannel",
                ConditionPresence.Absent,
                "Live camera AI observed " +
                latestDetectedFormat +
                " on the receiver display."
            );


            SetStatus(
                "Detected: " +
                latestDetectedFormat +
                "\nMultichannel input confirmed."
            );


            Debug.Log(
                "=== CAMERA EVIDENCE ACCEPTED ==="
            );


            Debug.Log(
                "Incoming audio format = " +
                latestDetectedFormat
            );


            Debug.Log(
                "source_not_multichannel = Absent"
            );


            if (advanceAfterAcceptedEvidence)
            {
                SelectNextStepAfterEvidence();
            }


            return;
        }


        // =====================================================
        // STEREO / TWO-CHANNEL INPUT
        // =====================================================

        if (
            ContainsAny(
                lower,

                "stereo",
                "2.0",
                "two channel",
                "two-channel",
                "2 channel",
                "2-channel",
                "pcm 2"
            )
        )
        {
            latestDetectedFormat =
                "Stereo / 2-channel";


            latestEvidenceAccepted =
                true;


            troubleshootingController.RecordObservation(
                "receiver_incoming_audio_format",
                latestDetectedFormat,
                EvidenceSourceType.Image,
                "live_camera_receiver_display",
                ObservationValidity.Current
            );


            troubleshootingController.SetConditionPresence(
                "source_not_multichannel",
                ConditionPresence.Present,
                "Live camera AI observed stereo/two-channel input."
            );


            SetStatus(
                "Detected: Stereo / 2-channel\n" +
                "The source is not currently supplying multichannel audio."
            );


            Debug.Log(
                "=== CAMERA EVIDENCE ACCEPTED ==="
            );


            Debug.Log(
                "Incoming audio format = Stereo / 2-channel"
            );


            Debug.Log(
                "source_not_multichannel = Present"
            );


            if (advanceAfterAcceptedEvidence)
            {
                SelectNextStepAfterEvidence();
            }


            return;
        }


        // =====================================================
        // UNKNOWN
        // =====================================================

        latestDetectedFormat =
            "Unknown";


        latestEvidenceAccepted =
            false;


        troubleshootingController.RecordObservation(
            "receiver_incoming_audio_format",
            "unknown",
            EvidenceSourceType.Image,
            "live_camera_receiver_display",
            ObservationValidity.Unknown
        );


        SetStatus(
            "I can see the receiver, but I cannot confidently " +
            "read the audio format.\nMove closer to the display " +
            "and scan again."
        );


        Debug.LogWarning(
            "ContextLens Evidence: Audio format remains Unknown."
        );
    }


    // =========================================================
    // AUTOMATIC NEXT STEP
    // =========================================================

    private void SelectNextStepAfterEvidence()
    {
        FindReferences();


        if (experimentModeController == null)
        {
            Debug.LogWarning(
                "ContextLens Evidence: Experiment Mode Controller " +
                "was not found."
            );


            return;
        }


        Debug.Log(
            "ContextLens Evidence: Valid current-step evidence " +
            "accepted. Selecting the next troubleshooting step."
        );


        experimentModeController
            .SelectNextStep();
    }


    // =========================================================
    // MULTICHANNEL LABEL
    // =========================================================

    private string DetectMultichannelLabel(
        string lower)
    {
        if (
            lower.Contains("dolby digital+") ||
            lower.Contains("dolby digital plus")
        )
        {
            return
                "Dolby Digital+";
        }


        if (lower.Contains("dolby digital"))
        {
            return
                "Dolby Digital";
        }


        if (lower.Contains("dolby surround"))
        {
            return
                "Dolby Surround";
        }


        if (lower.Contains("dts"))
        {
            return
                "DTS";
        }


        if (lower.Contains("7.1"))
        {
            return
                "7.1 multichannel";
        }


        if (lower.Contains("5.1"))
        {
            return
                "5.1 multichannel";
        }


        return
            "Multichannel audio";
    }


    // =========================================================
    // HELPERS
    // =========================================================

    private bool ContainsAny(
        string text,
        params string[] values)
    {
        if (
            string.IsNullOrWhiteSpace(text) ||
            values == null
        )
        {
            return false;
        }


        foreach (string value in values)
        {
            if (
                !string.IsNullOrWhiteSpace(value) &&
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


    private void SetStatus(
        string message)
    {
        if (statusText != null)
        {
            statusText.text =
                message;
        }
    }


    private bool HasActiveHomeTheaterSession()
    {
        return
            troubleshootingController != null &&
            troubleshootingController.HasActiveSession() &&
            troubleshootingController.CurrentSession != null;
    }


    // =========================================================
    // DEVELOPMENT TESTS
    // =========================================================

    [ContextMenu(
        "DEV TEST - Simulate Stereo / 2-Channel Input"
    )]
    public void DevSimulateStereoInput()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            Debug.LogWarning(
                "Home Theater DEV TEST: No active troubleshooting session."
            );


            return;
        }


        AnalysisResult simulatedEvidence =
            new AnalysisResult();


        simulatedEvidence.objectName =
            "AV receiver display";

        simulatedEvidence.category =
            "Home theater receiver";

        simulatedEvidence.description =
            "The receiver display reports Stereo 2.0 input.";


        Debug.Log(
            "=== HOME THEATER DEV TEST: STEREO INPUT ==="
        );


        ProcessIncomingAudioEvidence(
            simulatedEvidence,
            true
        );
    }


    [ContextMenu(
        "DEV TEST - Simulate Dolby Digital 5.1 Input"
    )]
    public void DevSimulateMultichannelInput()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            Debug.LogWarning(
                "Home Theater DEV TEST: No active troubleshooting session."
            );


            return;
        }


        AnalysisResult simulatedEvidence =
            new AnalysisResult();


        simulatedEvidence.objectName =
            "AV receiver display";

        simulatedEvidence.category =
            "Home theater receiver";

        simulatedEvidence.description =
            "The receiver display reports Dolby Digital 5.1 " +
            "multichannel input.";


        Debug.Log(
            "=== HOME THEATER DEV TEST: MULTICHANNEL INPUT ==="
        );


        ProcessIncomingAudioEvidence(
            simulatedEvidence,
            true
        );
    }


    // =========================================================
    // SOURCE CORRECTIVE ACTION
    // =========================================================

    [ContextMenu(
        "DEV TEST - Attempt Restore Multichannel Source"
    )]
    public void DevAttemptRestoreMultichannelSource()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionAttempt(
            "ht_action_restore_multichannel_source",
            "Restore multichannel output from the source"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "ATTEMPT RESTORE MULTICHANNEL SOURCE ==="
        );
    }


    [ContextMenu(
        "DEV TEST - Observe Multichannel Source Restored"
    )]
    public void DevObserveMultichannelSourceRestored()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "receiver_incoming_audio_format",
            "Dolby Digital 5.1",
            EvidenceSourceType.User,
            "dev_test_post_action_multichannel_source",
            ObservationValidity.Current
        );


        troubleshootingController.RecordActionResult(
            "ht_action_restore_multichannel_source",
            ActionResultStatus.Success,
            "dev_test_post_action_multichannel_source",
            "source_not_multichannel",
            ConditionPresence.Absent
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "MULTICHANNEL SOURCE RESTORED ==="
        );


        SelectNextStepAfterEvidence();
    }


    // =========================================================
    // PICTURE
    // =========================================================

    [ContextMenu(
        "DEV TEST - Simulate Projected Image Too Small"
    )]
    public void DevSimulateProjectedImageTooSmall()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "projected_image_geometry",
            "too_small_or_incorrect",
            EvidenceSourceType.User,
            "dev_test_projected_image_geometry",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "picture_sizing_mismatch",
            ConditionPresence.Present,
            "dev_test_projected_image_geometry"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "PROJECTED IMAGE TOO SMALL ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Simulate Projected Image Correct"
    )]
    public void DevSimulateProjectedImageCorrect()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "projected_image_geometry",
            "correct_size_and_geometry",
            EvidenceSourceType.User,
            "dev_test_projected_image_geometry",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "picture_sizing_mismatch",
            ConditionPresence.Absent,
            "dev_test_projected_image_geometry"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "PROJECTED IMAGE CORRECT ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Attempt Restore Picture Geometry"
    )]
    public void DevAttemptRestorePictureGeometry()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionAttempt(
            "ht_action_restore_picture_geometry",
            "Restore projected picture size and geometry"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "ATTEMPT RESTORE PICTURE GEOMETRY ==="
        );
    }


    [ContextMenu(
        "DEV TEST - Observe Picture Geometry Restored"
    )]
    public void DevObservePictureGeometryRestored()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionResult(
            "ht_action_restore_picture_geometry",
            ActionResultStatus.Success,
            "dev_test_post_action_picture_geometry",
            "picture_sizing_mismatch",
            ConditionPresence.Absent
        );


        troubleshootingController.RecordObservation(
            "projected_image_geometry",
            "restored_correct_size",
            EvidenceSourceType.User,
            "dev_test_post_action_picture_geometry",
            ObservationValidity.Current
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "PICTURE GEOMETRY RESTORED ==="
        );


        SelectNextStepAfterEvidence();
    }


    // =========================================================
    // LISTENING MODE
    // =========================================================

    [ContextMenu(
        "DEV TEST - Simulate Listening Mode Mismatch"
    )]
    public void DevSimulateListeningModeMismatch()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "receiver_listening_mode",
            "mismatch",
            EvidenceSourceType.User,
            "dev_test_listening_mode",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "listening_mode_mismatch",
            ConditionPresence.Present,
            "dev_test_listening_mode"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "LISTENING MODE MISMATCH ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Simulate Listening Mode Correct"
    )]
    public void DevSimulateListeningModeCorrect()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "receiver_listening_mode",
            "correct_multichannel_mode",
            EvidenceSourceType.User,
            "dev_test_listening_mode",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "listening_mode_mismatch",
            ConditionPresence.Absent,
            "dev_test_listening_mode"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "LISTENING MODE CORRECT ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Attempt Restore Multichannel Listening Mode"
    )]
    public void DevAttemptRestoreMultichannelListeningMode()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionAttempt(
            "ht_action_set_multichannel_mode",
            "Set the receiver to the correct multichannel listening mode"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "ATTEMPT RESTORE LISTENING MODE ==="
        );
    }


    [ContextMenu(
        "DEV TEST - Observe Multichannel Listening Mode Restored"
    )]
    public void DevObserveMultichannelListeningModeRestored()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionResult(
            "ht_action_set_multichannel_mode",
            ActionResultStatus.Success,
            "dev_test_post_action_listening_mode",
            "listening_mode_mismatch",
            ConditionPresence.Absent
        );


        troubleshootingController.RecordObservation(
            "receiver_listening_mode",
            "multichannel_mode_restored",
            EvidenceSourceType.User,
            "dev_test_post_action_listening_mode",
            ObservationValidity.Current
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "LISTENING MODE RESTORED ==="
        );


        SelectNextStepAfterEvidence();
    }


    // =========================================================
    // SPEAKER TEST
    // =========================================================

    [ContextMenu(
        "DEV TEST - Simulate Internal Speaker Test Failure"
    )]
    public void DevSimulateInternalSpeakerTestFailure()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "internal_speaker_test",
            "failure",
            EvidenceSourceType.User,
            "dev_test_internal_speaker_test",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "speaker_path_issue",
            ConditionPresence.Present,
            "dev_test_internal_speaker_test"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "INTERNAL SPEAKER TEST FAILURE ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Simulate Internal Speaker Test Pass"
    )]
    public void DevSimulateInternalSpeakerTestPass()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "internal_speaker_test",
            "pass",
            EvidenceSourceType.User,
            "dev_test_internal_speaker_test",
            ObservationValidity.Current
        );


        troubleshootingController.SetConditionPresence(
            "speaker_path_issue",
            ConditionPresence.Absent,
            "dev_test_internal_speaker_test"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "INTERNAL SPEAKER TEST PASS ==="
        );


        SelectNextStepAfterEvidence();
    }


    [ContextMenu(
        "DEV TEST - Attempt Restore Speaker Configuration"
    )]
    public void DevAttemptRestoreSpeakerConfiguration()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionAttempt(
            "ht_action_restore_speaker_configuration",
            "Restore the receiver speaker configuration"
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "ATTEMPT RESTORE SPEAKER CONFIGURATION ==="
        );
    }


    [ContextMenu(
        "DEV TEST - Observe Speaker Configuration Restored"
    )]
    public void DevObserveSpeakerConfigurationRestored()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordActionResult(
            "ht_action_restore_speaker_configuration",
            ActionResultStatus.Success,
            "dev_test_post_action_speaker_configuration",
            "speaker_path_issue",
            ConditionPresence.Absent
        );


        troubleshootingController.RecordObservation(
            "internal_speaker_test",
            "pass_after_configuration_restore",
            EvidenceSourceType.User,
            "dev_test_post_action_speaker_configuration",
            ObservationValidity.Current
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "SPEAKER CONFIGURATION RESTORED ==="
        );


        SelectNextStepAfterEvidence();
    }


    // =========================================================
    // FINAL GOAL VERIFICATION
    // =========================================================

    [ContextMenu(
        "DEV TEST - Verify Original Home Theater Goal Success"
    )]
    public void DevVerifyOriginalHomeTheaterGoalSuccess()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "home_theater_final_verification",
            "full_size_video_and_multichannel_surround_working",
            EvidenceSourceType.User,
            "dev_test_final_home_theater_verification",
            ObservationValidity.Current
        );


        troubleshootingController.RecordGoalVerification(
            true,
            "dev_test_final_home_theater_verification",
            "Full-size projected video and multichannel surround audio are working."
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "VERIFY ORIGINAL GOAL SUCCESS ==="
        );


        Debug.Log(
            "Original Home Theater Goal = VERIFIED SUCCESS"
        );
    }


    [ContextMenu(
        "DEV TEST - Verify Original Home Theater Goal Failure"
    )]
    public void DevVerifyOriginalHomeTheaterGoalFailure()
    {
        FindReferences();


        if (!HasActiveHomeTheaterSession())
        {
            return;
        }


        troubleshootingController.RecordObservation(
            "home_theater_final_verification",
            "goal_not_restored",
            EvidenceSourceType.User,
            "dev_test_final_home_theater_verification",
            ObservationValidity.Current
        );


        troubleshootingController.RecordGoalVerification(
            false,
            "dev_test_final_home_theater_verification",
            "The original Home Theater goal has not been restored."
        );


        Debug.Log(
            "=== HOME THEATER DEV TEST: " +
            "VERIFY ORIGINAL GOAL FAILURE ==="
        );
    }


    // =========================================================
    // DEBUG
    // =========================================================

    [ContextMenu(
        "DEV - Log Latest Camera Evidence"
    )]
    public void DevLogLatestEvidence()
    {
        Debug.Log(
            "=== LATEST CAMERA EVIDENCE ==="
        );


        Debug.Log(
            "Accepted = " +
            latestEvidenceAccepted
        );


        Debug.Log(
            "Detected Format = " +
            latestDetectedFormat
        );


        Debug.Log(
            "Scan In Progress = " +
            scanInProgress
        );


        Debug.Log(
            "Raw AI Description = " +
            latestRawDescription
        );
    }
}