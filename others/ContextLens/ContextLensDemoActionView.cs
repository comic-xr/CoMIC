using System.Collections;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

[DefaultExecutionOrder(50000)]
public class ContextLensDemoActionView : MonoBehaviour
{
    /*
     * ============================================================
     * CONTEXTLENS DEMO ACTION VIEW — LIVE CAMERA VERSION
     * ============================================================
     *
     * DEMO / VISUALIZATION ONLY.
     *
     * DOES NOT CHANGE:
     * - TroubleshootingController
     * - Condition A / B / C
     * - evidence
     * - receiver scanning
     * - knowledge routing
     * - experiment logging
     * - verification
     * - current troubleshooting state
     *
     * This view temporarily hides the troubleshooting UI so that
     * the existing AR camera feed remains visible behind this UI.
     *
     * BACK restores the troubleshooting UI exactly where it was.
     * ============================================================
     */

    // ============================================================
    // COLORS
    // ============================================================

    private readonly Color dark =
        Hex("#031A26");

    private readonly Color card =
        Hex("#0C2B3B");

    private readonly Color card2 =
        Hex("#103447");

    private readonly Color buttonDark =
        Hex("#153D50");

    private readonly Color cyan =
        Hex("#72E8FF");

    private readonly Color cyanStrong =
        Hex("#43DDF8");

    private readonly Color white =
        Hex("#F6F9FB");

    private readonly Color secondary =
        Hex("#C4D0D7");

    private readonly Color muted =
        Hex("#8299A6");

    private readonly Color green =
        Hex("#70E9AE");

    private readonly Color border =
        Hex("#45DDF5");

    // ============================================================
    // REFERENCES FOUND AT RUNTIME
    // ============================================================

    private Canvas targetCanvas;

    private GameObject troubleshootingPanel;
    private GameObject scanPanel;

    private bool troubleshootingWasActive;
    private bool scanPanelWasActive;

    // ============================================================
    // GENERATED UI
    // ============================================================

    private GameObject launcherRoot;
    private Button launcherButton;

    private GameObject overlayRoot;

    private TMP_Text actionTitleText;
    private TMP_Text actionInstructionText;

    private TMP_Text beforeText;
    private TMP_Text afterText;

    private TMP_Text cameraActionLabel;

    private TMP_Text statusText;
    private TMP_Text progressText;

    private Image progressFill;

    private Button performButton;
    private TMP_Text performButtonText;

    private Button backButton;

    private Button[] presetButtons =
        new Button[6];

    private TMP_Text[] presetTexts =
        new TMP_Text[6];

    private Sprite roundedSprite;

    // ============================================================
    // STATE
    // ============================================================

    private int selectedActionIndex = 0;

    private bool overlayOpen = false;
    private bool actionRunning = false;
    private bool actionCompleted = false;

    private Coroutine progressRoutine;

    // ============================================================
    // ACTION PRESETS
    // ============================================================

    private readonly string[] actionNames =
    {
        "RECEIVER",
        "SURROUND",
        "PICTURE",
        "LISTENING",
        "SPEAKERS",
        "VERIFY"
    };

    private readonly string[] actionTitles =
    {
        "Scan receiver display",
        "Restore surround output",
        "Restore picture size",
        "Check listening mode",
        "Run speaker test",
        "Final verification"
    };

    private readonly string[] actionInstructions =
    {
        "Point the phone at the receiver display and keep the visible audio information inside the camera frame.",

        "Keep the receiver in view while restoring a multichannel source. Confirm the display changes from stereo audio to multichannel audio.",

        "Point the phone toward the projection screen. Use the projector control to restore the picture to the intended full-size view.",

        "Keep the receiver display in view and confirm that the receiver is using an appropriate listening mode.",

        "Point the phone toward the home-theater setup while playing test audio and confirming that the speaker path works.",

        "Show the corrected home theater and confirm that the full-size picture and surround audio now work together."
    };

    private readonly string[] beforeStates =
    {
        "RECEIVER DISPLAY",
        "DIGITAL STEREO",
        "SMALL PICTURE",
        "MODE CHECK",
        "SPEAKER PATH",
        "CORRECTED SYSTEM"
    };

    private readonly string[] afterStates =
    {
        "EVIDENCE CAPTURED",
        "DOLBY DIGITAL+",
        "FULL-SIZE PICTURE",
        "MODE CONFIRMED",
        "TEST PASSED",
        "GOAL VERIFIED"
    };

    private readonly string[] readyStatuses =
    {
        "Ready to observe receiver evidence",
        "Ready to restore multichannel output",
        "Ready to restore picture size",
        "Ready to confirm listening mode",
        "Ready to test the speaker path",
        "Ready for final verification"
    };

    private readonly string[] runningStatuses =
    {
        "Receiver observation in progress",
        "Perform the multichannel source correction",
        "Perform the projector picture correction",
        "Inspect the receiver listening mode",
        "Perform the speaker test",
        "Verify the corrected system"
    };

    private readonly string[] completedStatuses =
    {
        "Receiver evidence captured",
        "Multichannel output restored",
        "Picture size restored",
        "Listening mode confirmed",
        "Speaker test passed",
        "Troubleshooting goal verified"
    };

    // ============================================================
    // UNITY
    // ============================================================

    private void Awake()
    {
        FindCanvas();

        if (targetCanvas == null)
        {
            Debug.LogError(
                "ContextLensDemoActionView: Canvas not found."
            );

            enabled = false;
            return;
        }

        roundedSprite =
            CreateRoundedSprite();

        troubleshootingPanel =
            FindObjectAnywhere(
                targetCanvas.transform,
                "TroubleshootingPanel"
            );

        scanPanel =
            FindObjectAnywhere(
                targetCanvas.transform,
                "ScanPanel"
            );

        BuildLauncher();
        BuildOverlay();

        overlayRoot.SetActive(false);

        overlayOpen = false;
    }

    private void Update()
    {
        UpdateLauncherVisibility();
    }

    private void OnDisable()
    {
        if (overlayOpen)
        {
            RestoreNormalPanels();
        }
    }

    // ============================================================
    // FIND CANVAS
    // ============================================================

    private void FindCanvas()
    {
        targetCanvas =
            GetComponent<Canvas>();

        if (targetCanvas == null)
        {
            targetCanvas =
                GetComponentInParent<Canvas>();
        }

        if (targetCanvas == null)
        {
            targetCanvas =
                FindFirstObjectByType<Canvas>();
        }
    }

    // ============================================================
    // ACTION VIEW BUTTON
    // ============================================================

    private void BuildLauncher()
    {
        launcherRoot =
            MakeImage(
                targetCanvas.transform,
                "__ContextLens_ActionViewLauncher",
                cyanStrong
            );

        launcherRoot.transform.SetAsLastSibling();

        SetAnchoredRect(
            launcherRoot.GetComponent<RectTransform>(),
            0.67f,
            0.018f,
            0.95f,
            0.068f
        );

        Image image =
            launcherRoot.GetComponent<Image>();

        image.sprite =
            roundedSprite;

        image.type =
            Image.Type.Sliced;

        launcherButton =
            launcherRoot.AddComponent<Button>();

        launcherButton.targetGraphic =
            image;

        launcherButton.onClick.AddListener(
            ShowActionView
        );

        TMP_Text label =
            MakeText(
                launcherRoot.transform,
                "Label"
            );

        StretchFull(
            label.rectTransform,
            8f,
            3f,
            8f,
            3f
        );

        SetupText(
            label,
            11f,
            16f,
            FontStyles.Bold,
            dark,
            TextAlignmentOptions.Center
        );

        label.text =
            "ACTION VIEW";
    }

    private void UpdateLauncherVisibility()
    {
        if (launcherRoot == null)
        {
            return;
        }

        if (overlayOpen)
        {
            launcherRoot.SetActive(false);
            return;
        }

        bool show =
            troubleshootingPanel != null &&
            troubleshootingPanel.activeInHierarchy;

        launcherRoot.SetActive(show);
    }

    // ============================================================
    // BUILD OVERLAY
    // ============================================================

    private void BuildOverlay()
    {
        /*
         * IMPORTANT:
         *
         * This root intentionally has NO full-screen Image.
         *
         * Therefore the AR camera feed behind the Canvas
         * remains visible.
         */

        overlayRoot =
            new GameObject(
                "__ContextLens_DemoActionView",
                typeof(RectTransform)
            );

        overlayRoot.transform.SetParent(
            targetCanvas.transform,
            false
        );

        RectTransform rootRect =
            overlayRoot.GetComponent<RectTransform>();

        rootRect.anchorMin =
            Vector2.zero;

        rootRect.anchorMax =
            Vector2.one;

        rootRect.offsetMin =
            Vector2.zero;

        rootRect.offsetMax =
            Vector2.zero;

        overlayRoot.transform.SetAsLastSibling();

        BuildHeader();
        BuildActionCard();
        BuildCameraFrame();
        BuildProgressCard();
        BuildPresetSelector();
        BuildBottomButtons();
    }

    // ============================================================
    // HEADER
    // ============================================================

    private void BuildHeader()
    {
        GameObject header =
            MakeCard(
                overlayRoot.transform,
                "HeaderCard",
                new Color(
                    card.r,
                    card.g,
                    card.b,
                    0.96f
                )
            );

        SetAnchoredRect(
            header.GetComponent<RectTransform>(),
            0.035f,
            0.885f,
            0.965f,
            0.975f
        );

        TMP_Text brand =
            MakeText(
                header.transform,
                "Brand"
            );

        SetAnchoredRect(
            brand.rectTransform,
            0.045f,
            0.46f,
            0.67f,
            0.90f
        );

        SetupText(
            brand,
            19f,
            28f,
            FontStyles.Bold,
            white,
            TextAlignmentOptions.Left
        );

        brand.text =
            "ContextLens";

        TMP_Text subtitle =
            MakeText(
                header.transform,
                "Subtitle"
            );

        SetAnchoredRect(
            subtitle.rectTransform,
            0.045f,
            0.10f,
            0.68f,
            0.47f
        );

        SetupText(
            subtitle,
            10f,
            14f,
            FontStyles.Normal,
            secondary,
            TextAlignmentOptions.Left
        );

        subtitle.text =
            "Guided physical action";

        GameObject badge =
            MakeCard(
                header.transform,
                "LiveBadge",
                new Color(
                    green.r,
                    green.g,
                    green.b,
                    0.13f
                )
            );

        SetAnchoredRect(
            badge.GetComponent<RectTransform>(),
            0.72f,
            0.28f,
            0.94f,
            0.72f
        );

        TMP_Text badgeText =
            MakeText(
                badge.transform,
                "BadgeText"
            );

        StretchFull(
            badgeText.rectTransform,
            5f,
            2f,
            5f,
            2f
        );

        SetupText(
            badgeText,
            9f,
            12f,
            FontStyles.Bold,
            green,
            TextAlignmentOptions.Center
        );

        badgeText.text =
            "● LIVE CAMERA";
    }

    // ============================================================
    // ACTION INSTRUCTION CARD
    // ============================================================

    private void BuildActionCard()
    {
        GameObject actionCard =
            MakeCard(
                overlayRoot.transform,
                "ActionCard",
                new Color(
                    card.r,
                    card.g,
                    card.b,
                    0.94f
                )
            );

        SetAnchoredRect(
            actionCard.GetComponent<RectTransform>(),
            0.035f,
            0.730f,
            0.965f,
            0.872f
        );

        TMP_Text heading =
            MakeText(
                actionCard.transform,
                "Heading"
            );

        SetAnchoredRect(
            heading.rectTransform,
            0.045f,
            0.73f,
            0.95f,
            0.92f
        );

        SetupText(
            heading,
            9f,
            12f,
            FontStyles.Bold,
            cyan,
            TextAlignmentOptions.Left
        );

        heading.text =
            "CURRENT GUIDED ACTION";

        actionTitleText =
            MakeText(
                actionCard.transform,
                "Title"
            );

        SetAnchoredRect(
            actionTitleText.rectTransform,
            0.045f,
            0.43f,
            0.95f,
            0.75f
        );

        SetupText(
            actionTitleText,
            18f,
            25f,
            FontStyles.Bold,
            white,
            TextAlignmentOptions.Left
        );

        actionInstructionText =
            MakeText(
                actionCard.transform,
                "Instruction"
            );

        SetAnchoredRect(
            actionInstructionText.rectTransform,
            0.045f,
            0.07f,
            0.95f,
            0.40f
        );

        SetupText(
            actionInstructionText,
            10f,
            14f,
            FontStyles.Normal,
            secondary,
            TextAlignmentOptions.TopLeft
        );
    }

    // ============================================================
    // LIVE CAMERA FRAME
    // ============================================================

    private void BuildCameraFrame()
    {
        GameObject frame =
            MakeRect(
                overlayRoot.transform,
                "LiveCameraFrame"
            );

        SetAnchoredRect(
            frame.GetComponent<RectTransform>(),
            0.035f,
            0.315f,
            0.965f,
            0.715f
        );

        /*
         * Transparent center.
         *
         * The real AR camera feed remains visible through here.
         */

        MakeBorder(
            frame.transform,
            "TopBorder",
            0f,
            0.994f,
            1f,
            1f
        );

        MakeBorder(
            frame.transform,
            "BottomBorder",
            0f,
            0f,
            1f,
            0.006f
        );

        MakeBorder(
            frame.transform,
            "LeftBorder",
            0f,
            0f,
            0.006f,
            1f
        );

        MakeBorder(
            frame.transform,
            "RightBorder",
            0.994f,
            0f,
            1f,
            1f
        );

        // ---------------- CAMERA LABEL ----------------

        GameObject liveLabel =
            MakeCard(
                frame.transform,
                "CameraLabel",
                new Color(
                    dark.r,
                    dark.g,
                    dark.b,
                    0.82f
                )
            );

        SetAnchoredRect(
            liveLabel.GetComponent<RectTransform>(),
            0.025f,
            0.865f,
            0.35f,
            0.965f
        );

        TMP_Text liveText =
            MakeText(
                liveLabel.transform,
                "Text"
            );

        StretchFull(
            liveText.rectTransform,
            5f,
            2f,
            5f,
            2f
        );

        SetupText(
            liveText,
            9f,
            12f,
            FontStyles.Bold,
            green,
            TextAlignmentOptions.Center
        );

        liveText.text =
            "● LIVE PHYSICAL VIEW";

        // ---------------- ACTION LABEL ----------------

        GameObject actionBadge =
            MakeCard(
                frame.transform,
                "CameraActionBadge",
                new Color(
                    dark.r,
                    dark.g,
                    dark.b,
                    0.82f
                )
            );

        SetAnchoredRect(
            actionBadge.GetComponent<RectTransform>(),
            0.58f,
            0.865f,
            0.975f,
            0.965f
        );

        cameraActionLabel =
            MakeText(
                actionBadge.transform,
                "Text"
            );

        StretchFull(
            cameraActionLabel.rectTransform,
            5f,
            2f,
            5f,
            2f
        );

        SetupText(
            cameraActionLabel,
            8f,
            11f,
            FontStyles.Bold,
            cyan,
            TextAlignmentOptions.Center
        );

        // ---------------- STATE OVERLAY ----------------

        GameObject stateCard =
            MakeCard(
                frame.transform,
                "StateOverlay",
                new Color(
                    dark.r,
                    dark.g,
                    dark.b,
                    0.86f
                )
            );

        SetAnchoredRect(
            stateCard.GetComponent<RectTransform>(),
            0.025f,
            0.035f,
            0.975f,
            0.175f
        );

        beforeText =
            MakeText(
                stateCard.transform,
                "Before"
            );

        SetAnchoredRect(
            beforeText.rectTransform,
            0.025f,
            0.10f,
            0.41f,
            0.90f
        );

        SetupText(
            beforeText,
            9f,
            13f,
            FontStyles.Bold,
            secondary,
            TextAlignmentOptions.Center
        );

        TMP_Text arrow =
            MakeText(
                stateCard.transform,
                "Arrow"
            );

        SetAnchoredRect(
            arrow.rectTransform,
            0.42f,
            0.10f,
            0.58f,
            0.90f
        );

        SetupText(
            arrow,
            18f,
            25f,
            FontStyles.Bold,
            cyan,
            TextAlignmentOptions.Center
        );

        arrow.text =
            "→";

        afterText =
            MakeText(
                stateCard.transform,
                "After"
            );

        SetAnchoredRect(
            afterText.rectTransform,
            0.59f,
            0.10f,
            0.975f,
            0.90f
        );

        SetupText(
            afterText,
            9f,
            13f,
            FontStyles.Bold,
            muted,
            TextAlignmentOptions.Center
        );
    }

    // ============================================================
    // STATUS / PROGRESS
    // ============================================================

    private void BuildProgressCard()
    {
        GameObject progressCard =
            MakeCard(
                overlayRoot.transform,
                "ProgressCard",
                new Color(
                    card.r,
                    card.g,
                    card.b,
                    0.96f
                )
            );

        SetAnchoredRect(
            progressCard.GetComponent<RectTransform>(),
            0.035f,
            0.235f,
            0.965f,
            0.300f
        );

        statusText =
            MakeText(
                progressCard.transform,
                "Status"
            );

        SetAnchoredRect(
            statusText.rectTransform,
            0.04f,
            0.48f,
            0.76f,
            0.90f
        );

        SetupText(
            statusText,
            9f,
            13f,
            FontStyles.Bold,
            white,
            TextAlignmentOptions.Left
        );

        progressText =
            MakeText(
                progressCard.transform,
                "ProgressText"
            );

        SetAnchoredRect(
            progressText.rectTransform,
            0.77f,
            0.48f,
            0.95f,
            0.90f
        );

        SetupText(
            progressText,
            9f,
            12f,
            FontStyles.Bold,
            cyan,
            TextAlignmentOptions.Right
        );

        GameObject track =
            MakeImage(
                progressCard.transform,
                "Track",
                buttonDark
            );

        SetAnchoredRect(
            track.GetComponent<RectTransform>(),
            0.04f,
            0.15f,
            0.96f,
            0.34f
        );

        Image trackImage =
            track.GetComponent<Image>();

        trackImage.sprite =
            roundedSprite;

        trackImage.type =
            Image.Type.Sliced;

        GameObject fill =
            MakeImage(
                track.transform,
                "Fill",
                cyanStrong
            );

        RectTransform fillRect =
            fill.GetComponent<RectTransform>();

        fillRect.anchorMin =
            new Vector2(
                0f,
                0f
            );

        fillRect.anchorMax =
            new Vector2(
                0f,
                1f
            );

        fillRect.pivot =
            new Vector2(
                0f,
                0.5f
            );

        fillRect.offsetMin =
            Vector2.zero;

        fillRect.offsetMax =
            Vector2.zero;

        progressFill =
            fill.GetComponent<Image>();

        progressFill.sprite =
            roundedSprite;

        progressFill.type =
            Image.Type.Sliced;
    }

    // ============================================================
    // ACTION CHOOSER
    // ============================================================

    private void BuildPresetSelector()
    {
        GameObject selector =
            MakeCard(
                overlayRoot.transform,
                "ActionSelector",
                new Color(
                    card.r,
                    card.g,
                    card.b,
                    0.96f
                )
            );

        SetAnchoredRect(
            selector.GetComponent<RectTransform>(),
            0.035f,
            0.100f,
            0.965f,
            0.220f
        );

        for (
            int i = 0;
            i < 6;
            i++
        )
        {
            int row =
                i / 3;

            int column =
                i % 3;

            float left =
                0.025f +
                column * 0.325f;

            float right =
                left + 0.300f;

            float minY =
                row == 0
                    ? 0.54f
                    : 0.08f;

            float maxY =
                row == 0
                    ? 0.92f
                    : 0.46f;

            int captured =
                i;

            Button button =
                MakeButton(
                    selector.transform,
                    "Preset_" + i,
                    buttonDark
                );

            presetButtons[i] =
                button;

            SetAnchoredRect(
                button.GetComponent<RectTransform>(),
                left,
                minY,
                right,
                maxY
            );

            button.onClick.AddListener(
                () =>
                    SelectAction(
                        captured
                    )
            );

            TMP_Text label =
                MakeText(
                    button.transform,
                    "Label"
                );

            presetTexts[i] =
                label;

            StretchFull(
                label.rectTransform,
                3f,
                1f,
                3f,
                1f
            );

            SetupText(
                label,
                7f,
                10f,
                FontStyles.Bold,
                white,
                TextAlignmentOptions.Center
            );

            label.text =
                actionNames[i];
        }
    }

    // ============================================================
    // BOTTOM BUTTONS
    // ============================================================

    private void BuildBottomButtons()
    {
        backButton =
            MakeButton(
                overlayRoot.transform,
                "Back",
                buttonDark
            );

        SetAnchoredRect(
            backButton.GetComponent<RectTransform>(),
            0.035f,
            0.025f,
            0.29f,
            0.085f
        );

        backButton.onClick.AddListener(
            HideActionView
        );

        TMP_Text backLabel =
            MakeText(
                backButton.transform,
                "Label"
            );

        StretchFull(
            backLabel.rectTransform,
            4f,
            2f,
            4f,
            2f
        );

        SetupText(
            backLabel,
            9f,
            13f,
            FontStyles.Bold,
            white,
            TextAlignmentOptions.Center
        );

        backLabel.text =
            "BACK";

        performButton =
            MakeButton(
                overlayRoot.transform,
                "Perform",
                cyan
            );

        SetAnchoredRect(
            performButton.GetComponent<RectTransform>(),
            0.31f,
            0.025f,
            0.965f,
            0.085f
        );

        performButton.onClick.AddListener(
            HandlePerformButton
        );

        performButtonText =
            MakeText(
                performButton.transform,
                "Label"
            );

        StretchFull(
            performButtonText.rectTransform,
            4f,
            2f,
            4f,
            2f
        );

        SetupText(
            performButtonText,
            9f,
            14f,
            FontStyles.Bold,
            dark,
            TextAlignmentOptions.Center
        );
    }

    // ============================================================
    // SHOW ACTION VIEW
    // ============================================================

    public void ShowActionView()
    {
        if (overlayOpen)
        {
            return;
        }

        troubleshootingWasActive =
            troubleshootingPanel != null &&
            troubleshootingPanel.activeSelf;

        scanPanelWasActive =
            scanPanel != null &&
            scanPanel.activeSelf;

        /*
         * Hide normal UI panels.
         *
         * This exposes the AR camera background.
         */
        if (troubleshootingPanel != null)
        {
            troubleshootingPanel.SetActive(false);
        }

        if (scanPanel != null)
        {
            scanPanel.SetActive(false);
        }

        overlayOpen =
            true;

        overlayRoot.SetActive(true);

        overlayRoot.transform.SetAsLastSibling();

        if (launcherRoot != null)
        {
            launcherRoot.SetActive(false);
        }

        SelectAction(
            selectedActionIndex
        );
    }

    // ============================================================
    // HIDE ACTION VIEW
    // ============================================================

    public void HideActionView()
    {
        if (!overlayOpen)
        {
            if (overlayRoot != null)
            {
                overlayRoot.SetActive(false);
            }

            return;
        }

        if (progressRoutine != null)
        {
            StopCoroutine(
                progressRoutine
            );

            progressRoutine = null;
        }

        overlayOpen =
            false;

        actionRunning =
            false;

        if (overlayRoot != null)
        {
            overlayRoot.SetActive(false);
        }

        RestoreNormalPanels();

        UpdateLauncherVisibility();
    }

    private void RestoreNormalPanels()
    {
        if (troubleshootingPanel != null)
        {
            troubleshootingPanel.SetActive(
                troubleshootingWasActive
            );
        }

        if (scanPanel != null)
        {
            scanPanel.SetActive(
                scanPanelWasActive
            );
        }
    }

    // ============================================================
    // SELECT ACTION
    // ============================================================

    private void SelectAction(
        int index
    )
    {
        index =
            Mathf.Clamp(
                index,
                0,
                actionTitles.Length - 1
            );

        selectedActionIndex =
            index;

        if (progressRoutine != null)
        {
            StopCoroutine(
                progressRoutine
            );

            progressRoutine = null;
        }

        actionRunning =
            false;

        actionCompleted =
            false;

        actionTitleText.text =
            actionTitles[index];

        actionInstructionText.text =
            actionInstructions[index];

        beforeText.text =
            beforeStates[index];

        afterText.text =
            afterStates[index];

        afterText.color =
            muted;

        cameraActionLabel.text =
            actionNames[index];

        statusText.text =
            readyStatuses[index];

        statusText.color =
            white;

        progressText.text =
            "READY";

        progressText.color =
            cyan;

        SetProgress(
            0f
        );

        performButtonText.text =
            "START GUIDED ACTION";

        performButton.interactable =
            true;

        UpdatePresetVisuals();
    }

    private void UpdatePresetVisuals()
    {
        for (
            int i = 0;
            i < presetButtons.Length;
            i++
        )
        {
            if (presetButtons[i] == null)
            {
                continue;
            }

            Image image =
                presetButtons[i]
                    .GetComponent<Image>();

            if (image != null)
            {
                image.color =
                    i == selectedActionIndex
                        ? new Color(
                            cyanStrong.r,
                            cyanStrong.g,
                            cyanStrong.b,
                            0.30f
                        )
                        : buttonDark;
            }

            if (presetTexts[i] != null)
            {
                presetTexts[i].color =
                    i == selectedActionIndex
                        ? cyan
                        : white;
            }
        }
    }

    // ============================================================
    // GUIDED ACTION BUTTON
    // ============================================================

    private void HandlePerformButton()
    {
        if (actionCompleted)
        {
            SelectAction(
                selectedActionIndex
            );

            return;
        }

        if (!actionRunning)
        {
            BeginGuidedAction();
            return;
        }

        CompleteGuidedAction();
    }

    private void BeginGuidedAction()
    {
        actionRunning =
            true;

        actionCompleted =
            false;

        statusText.text =
            runningStatuses[
                selectedActionIndex
            ];

        statusText.color =
            cyan;

        progressText.text =
            "ACTIVE";

        performButtonText.text =
            "MARK ACTION COMPLETE";

        afterText.color =
            muted;

        if (progressRoutine != null)
        {
            StopCoroutine(
                progressRoutine
            );
        }

        progressRoutine =
            StartCoroutine(
                AnimateActiveProgress()
            );
    }

    /*
     * The bar intentionally stops before 100%.
     *
     * It does NOT pretend that ContextLens performed
     * the real physical action automatically.
     *
     * The user performs the physical action in the
     * live camera view, then presses MARK ACTION COMPLETE.
     */
    private IEnumerator AnimateActiveProgress()
    {
        float duration =
            1.4f;

        float elapsed =
            0f;

        while (elapsed < duration)
        {
            elapsed +=
                Time.unscaledDeltaTime;

            float value =
                Mathf.Lerp(
                    0.08f,
                    0.72f,
                    Mathf.Clamp01(
                        elapsed / duration
                    )
                );

            SetProgress(
                value
            );

            yield return null;
        }

        SetProgress(
            0.72f
        );

        progressRoutine =
            null;
    }

    private void CompleteGuidedAction()
    {
        if (progressRoutine != null)
        {
            StopCoroutine(
                progressRoutine
            );

            progressRoutine =
                null;
        }

        actionRunning =
            false;

        actionCompleted =
            true;

        SetProgress(
            1f
        );

        progressText.text =
            "COMPLETE";

        progressText.color =
            green;

        afterText.color =
            green;

        statusText.text =
            completedStatuses[
                selectedActionIndex
            ];

        statusText.color =
            green;

        performButtonText.text =
            "ACTION COMPLETE • RESET";
    }

    // ============================================================
    // PROGRESS
    // ============================================================

    private void SetProgress(
        float normalized
    )
    {
        if (progressFill == null)
        {
            return;
        }

        normalized =
            Mathf.Clamp01(
                normalized
            );

        RectTransform rect =
            progressFill.rectTransform;

        rect.anchorMin =
            new Vector2(
                0f,
                0f
            );

        rect.anchorMax =
            new Vector2(
                normalized,
                1f
            );

        rect.offsetMin =
            Vector2.zero;

        rect.offsetMax =
            Vector2.zero;
    }

    // ============================================================
    // UI HELPERS
    // ============================================================

    private GameObject MakeRect(
        Transform parent,
        string name
    )
    {
        GameObject obj =
            new GameObject(
                name,
                typeof(RectTransform)
            );

        obj.transform.SetParent(
            parent,
            false
        );

        return obj;
    }

    private GameObject MakeCard(
        Transform parent,
        string name,
        Color color
    )
    {
        GameObject obj =
            MakeImage(
                parent,
                name,
                color
            );

        Image image =
            obj.GetComponent<Image>();

        image.sprite =
            roundedSprite;

        image.type =
            Image.Type.Sliced;

        image.raycastTarget =
            false;

        return obj;
    }

    private GameObject MakeImage(
        Transform parent,
        string name,
        Color color
    )
    {
        GameObject obj =
            new GameObject(
                name,
                typeof(RectTransform),
                typeof(CanvasRenderer),
                typeof(Image)
            );

        obj.transform.SetParent(
            parent,
            false
        );

        Image image =
            obj.GetComponent<Image>();

        image.color =
            color;

        return obj;
    }

    private Button MakeButton(
        Transform parent,
        string name,
        Color color
    )
    {
        GameObject obj =
            MakeImage(
                parent,
                name,
                color
            );

        Image image =
            obj.GetComponent<Image>();

        image.sprite =
            roundedSprite;

        image.type =
            Image.Type.Sliced;

        Button button =
            obj.AddComponent<Button>();

        button.targetGraphic =
            image;

        return button;
    }

    private TMP_Text MakeText(
        Transform parent,
        string name
    )
    {
        GameObject obj =
            new GameObject(
                name,
                typeof(RectTransform),
                typeof(CanvasRenderer),
                typeof(TextMeshProUGUI)
            );

        obj.transform.SetParent(
            parent,
            false
        );

        TextMeshProUGUI text =
            obj.GetComponent<TextMeshProUGUI>();

        if (TMP_Settings.defaultFontAsset != null)
        {
            text.font =
                TMP_Settings.defaultFontAsset;
        }

        text.raycastTarget =
            false;

        return text;
    }

    private void SetupText(
        TMP_Text text,
        float minimum,
        float maximum,
        FontStyles style,
        Color color,
        TextAlignmentOptions alignment
    )
    {
        text.enableAutoSizing =
            true;

        text.fontSizeMin =
            minimum;

        text.fontSizeMax =
            maximum;

        text.fontStyle =
            style;

        text.color =
            color;

        text.alignment =
            alignment;

        text.enableWordWrapping =
            true;

        text.overflowMode =
            TextOverflowModes.Overflow;

        text.raycastTarget =
            false;
    }

    private void MakeBorder(
        Transform parent,
        string name,
        float minX,
        float minY,
        float maxX,
        float maxY
    )
    {
        GameObject obj =
            MakeImage(
                parent,
                name,
                new Color(
                    border.r,
                    border.g,
                    border.b,
                    0.90f
                )
            );

        Image image =
            obj.GetComponent<Image>();

        image.raycastTarget =
            false;

        SetAnchoredRect(
            obj.GetComponent<RectTransform>(),
            minX,
            minY,
            maxX,
            maxY
        );
    }

    private void SetAnchoredRect(
        RectTransform rect,
        float minX,
        float minY,
        float maxX,
        float maxY
    )
    {
        rect.anchorMin =
            new Vector2(
                minX,
                minY
            );

        rect.anchorMax =
            new Vector2(
                maxX,
                maxY
            );

        rect.pivot =
            new Vector2(
                0.5f,
                0.5f
            );

        rect.offsetMin =
            Vector2.zero;

        rect.offsetMax =
            Vector2.zero;

        rect.localScale =
            Vector3.one;

        rect.localRotation =
            Quaternion.identity;
    }

    private void StretchFull(
        RectTransform rect,
        float left,
        float bottom,
        float right,
        float top
    )
    {
        rect.anchorMin =
            Vector2.zero;

        rect.anchorMax =
            Vector2.one;

        rect.offsetMin =
            new Vector2(
                left,
                bottom
            );

        rect.offsetMax =
            new Vector2(
                -right,
                -top
            );

        rect.localScale =
            Vector3.one;
    }

    private GameObject FindObjectAnywhere(
        Transform parent,
        string wantedName
    )
    {
        if (parent.name == wantedName)
        {
            return parent.gameObject;
        }

        foreach (Transform child in parent)
        {
            GameObject result =
                FindObjectAnywhere(
                    child,
                    wantedName
                );

            if (result != null)
            {
                return result;
            }
        }

        return null;
    }

    // ============================================================
    // ROUNDED SPRITE
    // ============================================================

    private Sprite CreateRoundedSprite()
    {
        const int size =
            64;

        const int radius =
            14;

        Texture2D texture =
            new Texture2D(
                size,
                size,
                TextureFormat.RGBA32,
                false
            );

        texture.filterMode =
            FilterMode.Bilinear;

        texture.wrapMode =
            TextureWrapMode.Clamp;

        Color transparent =
            new Color(
                1f,
                1f,
                1f,
                0f
            );

        for (int y = 0; y < size; y++)
        {
            for (int x = 0; x < size; x++)
            {
                bool inside =
                    InsideRoundedRect(
                        x,
                        y,
                        size,
                        size,
                        radius
                    );

                texture.SetPixel(
                    x,
                    y,
                    inside
                        ? Color.white
                        : transparent
                );
            }
        }

        texture.Apply();

        Sprite sprite =
            Sprite.Create(
                texture,
                new Rect(
                    0f,
                    0f,
                    size,
                    size
                ),
                new Vector2(
                    0.5f,
                    0.5f
                ),
                100f,
                0,
                SpriteMeshType.FullRect,
                new Vector4(
                    radius,
                    radius,
                    radius,
                    radius
                )
            );

        sprite.name =
            "ContextLens_ActionView_Rounded";

        return sprite;
    }

    private bool InsideRoundedRect(
        int x,
        int y,
        int width,
        int height,
        int radius
    )
    {
        if (
            x >= radius &&
            x < width - radius
        )
        {
            return true;
        }

        if (
            y >= radius &&
            y < height - radius
        )
        {
            return true;
        }

        int centerX =
            x < radius
                ? radius
                : width - radius - 1;

        int centerY =
            y < radius
                ? radius
                : height - radius - 1;

        int dx =
            x - centerX;

        int dy =
            y - centerY;

        return
            dx * dx +
            dy * dy <=
            radius * radius;
    }

    // ============================================================
    // COLOR
    // ============================================================

    private static Color Hex(
        string value
    )
    {
        Color color;

        if (
            ColorUtility.TryParseHtmlString(
                value,
                out color
            )
        )
        {
            return color;
        }

        return Color.white;
    }
}