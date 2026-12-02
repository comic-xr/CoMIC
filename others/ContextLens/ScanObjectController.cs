using UnityEngine;
using UnityEngine.XR.ARFoundation;
using UnityEngine.XR.ARSubsystems;
using UnityEngine.Networking;
using UnityEngine.UI;
using TMPro;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;

public class ScanObjectController : MonoBehaviour
{
    // =========================================================
    // CAMERA
    // =========================================================

    [Header("AR Camera")]
    [SerializeField]
    private ARCameraManager cameraManager;


    // =========================================================
    // BACKEND
    // =========================================================

    [Header("ContextLens Backend")]
    [SerializeField]
    private string backendUrl =
        "https://coexist-proximity-pushcart.ngrok-free.dev/scan";


    // =========================================================
    // SCAN RESULT UI
    // =========================================================

    [Header("Scan Result UI")]
    [SerializeField]
    private TMP_Text resultText;

    [SerializeField]
    private GameObject problemInputPanel;

    [SerializeField]
    private TMP_Text detectedDeviceText;

    [SerializeField]
    private TMP_InputField problemInputField;

    [SerializeField]
    private Button startTroubleshootingButton;


    // =========================================================
    // APP PANELS
    // =========================================================

    [Header("App Navigation")]
    [SerializeField]
    private GameObject scanPanel;

    [SerializeField]
    private GameObject troubleshootingPanel;


    // =========================================================
    // CONTEXTLENS
    // =========================================================

    [Header("Troubleshooting")]
    [SerializeField]
    private TroubleshootingController troubleshootingController;

    [SerializeField]
    private ContextLensKnowledgeRouter knowledgeRouter;

    [SerializeField]
    private ContextLensExperimentModeController experimentModeController;


    // =========================================================
    // LATEST SCAN
    // =========================================================

    [Header("Latest Scan Result")]
    [SerializeField]
    private string latestDeviceName = "";

    [SerializeField]
    private string latestCategory = "";

    [SerializeField]
    [TextArea(2, 5)]
    private string latestDescription = "";

    [SerializeField]
    private bool deviceSuccessfullyIdentified = false;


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
    // UNITY START
    // =========================================================

    private void Awake()
    {
        FindMissingReferences();


        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(false);
        }


        if (troubleshootingPanel != null)
        {
            troubleshootingPanel.SetActive(false);
        }


        if (scanPanel != null)
        {
            scanPanel.SetActive(true);
        }
    }


    // =========================================================
    // FIND COMPONENTS
    // =========================================================

    private void FindMissingReferences()
    {
        // -----------------------------------------------------
        // TROUBLESHOOTING CONTROLLER
        // -----------------------------------------------------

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


        // -----------------------------------------------------
        // KNOWLEDGE ROUTER
        // -----------------------------------------------------

        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                GetComponent<ContextLensKnowledgeRouter>();
        }


        if (knowledgeRouter == null)
        {
            knowledgeRouter =
                FindFirstObjectByType<ContextLensKnowledgeRouter>();
        }


        // -----------------------------------------------------
        // EXPERIMENT / NEXT-STEP CONTROLLER
        // -----------------------------------------------------

        if (experimentModeController == null)
        {
            experimentModeController =
                GetComponent<ContextLensExperimentModeController>();
        }


        if (experimentModeController == null)
        {
            experimentModeController =
                FindFirstObjectByType<ContextLensExperimentModeController>();
        }
    }


    // =========================================================
    // SCAN BUTTON
    // =========================================================

    public void OnScanButtonPressed()
    {
        Debug.Log(
            "ContextLens: Scan Device button pressed."
        );


        deviceSuccessfullyIdentified =
            false;


        latestDeviceName =
            "";


        latestCategory =
            "";


        latestDescription =
            "";


        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(false);
        }


        if (resultText != null)
        {
            resultText.text =
                "Scanning device...";
        }


        if (cameraManager == null)
        {
            Debug.LogError(
                "ContextLens: AR Camera Manager is not assigned."
            );


            if (resultText != null)
            {
                resultText.text =
                    "Camera is not available.";
            }


            return;
        }


        if (
            !cameraManager.TryAcquireLatestCpuImage(
                out XRCpuImage cpuImage
            )
        )
        {
            Debug.LogWarning(
                "ContextLens: Could not acquire camera image."
            );


            if (resultText != null)
            {
                resultText.text =
                    "Could not capture image. Try again.";
            }


            return;
        }


        var conversionParams =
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
                    Debug.LogError(
                        "ContextLens: Camera image conversion failed."
                    );


                    if (resultText != null)
                    {
                        resultText.text =
                            "Image processing failed.";
                    }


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
                        80
                    );


                string filePath =
                    Path.Combine(
                        Application.persistentDataPath,
                        "contextlens_scan.jpg"
                    );


                File.WriteAllBytes(
                    filePath,
                    jpgData
                );


                Debug.Log(
                    "ContextLens: Camera image captured successfully."
                );


                StartCoroutine(
                    UploadImage(
                        jpgData
                    )
                );


                Destroy(
                    texture
                );
            }
        );


        cpuImage.Dispose();
    }


    // =========================================================
    // UPLOAD IMAGE
    // =========================================================

    private IEnumerator UploadImage(
        byte[] jpgData)
    {
        Debug.Log(
            "ContextLens: Uploading image to backend..."
        );


        List<IMultipartFormSection> formData =
            new List<IMultipartFormSection>();


        formData.Add(
            new MultipartFormFileSection(
                "image",
                jpgData,
                "contextlens_scan.jpg",
                "image/jpeg"
            )
        );


        using (
            UnityWebRequest request =
                UnityWebRequest.Post(
                    backendUrl,
                    formData
                )
        )
        {
            yield return
                request.SendWebRequest();


            if (
                request.result ==
                UnityWebRequest.Result.Success
            )
            {
                string json =
                    request.downloadHandler.text;


                Debug.Log(
                    "ContextLens: Backend response: " +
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
                        "ContextLens: Could not parse scan response."
                    );


                    Debug.LogError(
                        exception.Message
                    );
                }


                if (
                    response != null &&
                    response.status == "success" &&
                    response.analysis != null &&
                    !string.IsNullOrWhiteSpace(
                        response.analysis.objectName
                    )
                )
                {
                    HandleSuccessfulIdentification(
                        response.analysis
                    );
                }
                else
                {
                    HandleIdentificationFailure();
                }
            }
            else
            {
                Debug.LogError(
                    "ContextLens: Upload failed: " +
                    request.error
                );


                if (resultText != null)
                {
                    resultText.text =
                        "Could not connect to ContextLens server.";
                }
            }
        }
    }


    // =========================================================
    // DEVICE IDENTIFIED
    // =========================================================

    private void HandleSuccessfulIdentification(
        AnalysisResult analysis)
    {
        deviceSuccessfullyIdentified =
            true;


        latestDeviceName =
            string.IsNullOrWhiteSpace(
                analysis.objectName
            )
                ? "Unknown Device"
                : analysis.objectName.Trim();


        latestCategory =
            string.IsNullOrWhiteSpace(
                analysis.category
            )
                ? "Technology Device"
                : analysis.category.Trim();


        latestDescription =
            string.IsNullOrWhiteSpace(
                analysis.description
            )
                ? "Device identified by ContextLens."
                : analysis.description.Trim();


        Debug.Log(
            "=== CONTEXTLENS DEVICE IDENTIFIED ==="
        );


        Debug.Log(
            "Device: " +
            latestDeviceName
        );


        Debug.Log(
            "Category: " +
            latestCategory
        );


        Debug.Log(
            "Description: " +
            latestDescription
        );


        if (resultText != null)
        {
            resultText.text =
                latestDeviceName +
                "\n\n" +

                latestCategory +
                "\n\n" +

                latestDescription;
        }


        if (detectedDeviceText != null)
        {
            detectedDeviceText.text =
                latestDeviceName +
                "\n" +
                latestCategory;
        }


        if (problemInputField != null)
        {
            problemInputField.text =
                "";
        }


        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(
                true
            );
        }


        if (startTroubleshootingButton != null)
        {
            startTroubleshootingButton.interactable =
                true;
        }
    }


    // =========================================================
    // IDENTIFICATION FAILED
    // =========================================================

    private void HandleIdentificationFailure()
    {
        deviceSuccessfullyIdentified =
            false;


        latestDeviceName =
            "";


        latestCategory =
            "";


        latestDescription =
            "";


        if (resultText != null)
        {
            resultText.text =
                "I could not confidently identify this device.\n\n" +
                "Move closer and scan the device again.";
        }


        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(
                false
            );
        }
    }


    // =========================================================
    // START TROUBLESHOOTING
    // =========================================================

    public void OnStartTroubleshootingPressed()
    {
        // -----------------------------------------------------
        // REQUIRE DEVICE
        // -----------------------------------------------------

        if (!deviceSuccessfullyIdentified)
        {
            Debug.LogWarning(
                "ContextLens: Troubleshooting cannot start because no device has been identified."
            );


            if (resultText != null)
            {
                resultText.text =
                    "Scan a device first.";
            }


            return;
        }


        // -----------------------------------------------------
        // REQUIRE USER PROBLEM
        // -----------------------------------------------------

        string userProblem =
            "";


        if (problemInputField != null)
        {
            userProblem =
                problemInputField.text;
        }


        if (
            string.IsNullOrWhiteSpace(
                userProblem
            )
        )
        {
            Debug.LogWarning(
                "ContextLens: User problem is empty."
            );


            if (problemInputField != null)
            {
                problemInputField.ActivateInputField();
            }


            if (resultText != null)
            {
                resultText.text =
                    latestDeviceName +
                    "\n\n" +
                    "Tell ContextLens what you are trying to fix.";
            }


            return;
        }


        FindMissingReferences();


        if (troubleshootingController == null)
        {
            Debug.LogError(
                "ContextLens: TroubleshootingController was not found."
            );


            return;
        }


        string deviceId =
            CreateSafeDeviceId(
                latestDeviceName
            );


        string goal =
            BuildInitialGoal(
                latestDeviceName,
                userProblem
            );


        // =====================================================
        // 1. CREATE AUTHORITATIVE SESSION
        // =====================================================

        troubleshootingController
            .StartSessionFromDetectedDevice(
                deviceId,
                latestDeviceName,
                userProblem,
                goal
            );


        // =====================================================
        // 2. SAVE INITIAL VISUAL EVIDENCE
        // =====================================================

        troubleshootingController.RecordObservation(
            "device_category",
            latestCategory,
            EvidenceSourceType.Image,
            "initial_device_scan",
            ObservationValidity.Current
        );


        troubleshootingController.RecordObservation(
            "initial_visual_description",
            latestDescription,
            EvidenceSourceType.Image,
            "initial_device_scan",
            ObservationValidity.Current
        );


        // =====================================================
        // 3. LOAD KNOWLEDGE
        // =====================================================

        if (knowledgeRouter != null)
        {
            knowledgeRouter
                .LoadKnowledgeForCurrentSession();


            Debug.Log(
                "ContextLens: Knowledge mode = " +
                knowledgeRouter.ActiveKnowledgeMode
            );


            Debug.Log(
                "ContextLens: Active home theater scenario = " +
                knowledgeRouter.ActiveHomeTheaterScenario
            );


            Debug.Log(
                "ContextLens: Knowledge description = " +
                knowledgeRouter.ActiveKnowledgeDescription
            );
        }
        else
        {
            Debug.LogWarning(
                "ContextLens: Knowledge Router was not found."
            );
        }


        // =====================================================
        // 4. NAVIGATE TO TROUBLESHOOTING SCREEN
        // =====================================================

        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(
                false
            );
        }


        if (scanPanel != null)
        {
            scanPanel.SetActive(
                false
            );
        }


        if (troubleshootingPanel != null)
        {
            troubleshootingPanel.SetActive(
                true
            );
        }


        // =====================================================
        // 5. AUTOMATIC FIRST ADAPTIVE CHECK
        // =====================================================

        /*
         * For the curated home-theater demo, the app should
         * immediately choose the first evidence request.
         *
         * No developer menu.
         * No extra Next Check click.
         */

        if (
            knowledgeRouter != null &&
            knowledgeRouter.ActiveKnowledgeMode ==
                ContextLensKnowledgeMode.CuratedHomeTheater
        )
        {
            if (experimentModeController != null)
            {
                Debug.Log(
                    "ContextLens: Automatically selecting first adaptive troubleshooting step."
                );


                experimentModeController
                    .SelectNextStep();
            }
            else
            {
                Debug.LogWarning(
                    "ContextLens: Experiment Mode Controller was not found."
                );
            }
        }


        // =====================================================
        // 6. LOG START STATE
        // =====================================================

        Debug.Log(
            "=== CONTEXTLENS TROUBLESHOOTING STARTED ==="
        );


        Debug.Log(
            "Device ID: " +
            deviceId
        );


        Debug.Log(
            "Device: " +
            latestDeviceName
        );


        Debug.Log(
            "Problem: " +
            userProblem
        );


        Debug.Log(
            "Current controller goal: " +
            troubleshootingController
                .CurrentSession
                .currentGoal
        );
    }


    // =========================================================
    // INITIAL GOAL
    // =========================================================

    private string BuildInitialGoal(
        string deviceName,
        string userProblem)
    {
        return
            "Resolve the reported problem on " +
            deviceName +
            ": " +
            userProblem.Trim();
    }


    // =========================================================
    // DEVICE ID
    // =========================================================

    private string CreateSafeDeviceId(
        string deviceName)
    {
        if (
            string.IsNullOrWhiteSpace(
                deviceName
            )
        )
        {
            return
                "unknown_device";
        }


        StringBuilder builder =
            new StringBuilder();


        string lower =
            deviceName
                .Trim()
                .ToLowerInvariant();


        bool previousWasUnderscore =
            false;


        foreach (
            char character
            in lower
        )
        {
            if (
                char.IsLetterOrDigit(
                    character
                )
            )
            {
                builder.Append(
                    character
                );


                previousWasUnderscore =
                    false;
            }
            else
            {
                if (!previousWasUnderscore)
                {
                    builder.Append(
                        '_'
                    );


                    previousWasUnderscore =
                        true;
                }
            }
        }


        string result =
            builder
                .ToString()
                .Trim('_');


        if (
            string.IsNullOrWhiteSpace(
                result
            )
        )
        {
            return
                "unknown_device";
        }


        return
            result;
    }


    // =========================================================
    // RETURN TO SCAN
    // =========================================================

    public void ReturnToScanScreen()
    {
        deviceSuccessfullyIdentified =
            false;


        latestDeviceName =
            "";


        latestCategory =
            "";


        latestDescription =
            "";


        if (problemInputField != null)
        {
            problemInputField.text =
                "";
        }


        if (problemInputPanel != null)
        {
            problemInputPanel.SetActive(
                false
            );
        }


        if (troubleshootingPanel != null)
        {
            troubleshootingPanel.SetActive(
                false
            );
        }


        if (scanPanel != null)
        {
            scanPanel.SetActive(
                true
            );
        }


        if (troubleshootingController != null)
        {
            troubleshootingController
                .ClearCurrentSession();
        }


        if (resultText != null)
        {
            resultText.text =
                "Point the camera at a device and scan it.";
        }
    }
}