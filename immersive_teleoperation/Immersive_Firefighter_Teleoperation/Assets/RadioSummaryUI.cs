using UnityEngine;
using TMPro;
using System.Collections.Generic;

public class RadioSummaryUI : MonoBehaviour
{
    [Header("UI Reference")]
    public TextMeshProUGUI radioSummaryTextField;
    
    [Header("Display Settings")]
    public int maxLinesOnHUD = 4;
    public string readyMessage = "RADIO READY";
    
    private Queue<string> activeMessages = new Queue<string>();

    void Start()
    {
        if (radioSummaryTextField != null)
        {
            radioSummaryTextField.text = readyMessage;
        }
        else
        {
            Debug.LogWarning("RadioSummaryTextField is not assigned in RadioSummaryUI!");
        }
    }

    public void AddSummaryMessage(RadioMessage msg)
    {
        // Format the message with color tags based on urgency
        
        string colorTag = "<color=white>";

        if (msg.urgency == UrgencyLevel.Emergency)
            colorTag = "<color=#F87171>";
        else if (msg.urgency == UrgencyLevel.Warning)
            colorTag = "<color=#F4CE54>";

        string formattedText =
            $"{colorTag}[{msg.senderUnit}]</color> " + $"<color=white>{msg.messageContent}</color>";

        // Add to queue
        activeMessages.Enqueue(formattedText);

        // Keep queue size restricted to avoid cluttering the HUD
        if (activeMessages.Count > maxLinesOnHUD)
        {
            activeMessages.Dequeue();
        }

        // Update the TextMeshPro UI element
        UpdateHUDDisplay();
        Debug.Log($"RadioSummaryUI wrote HUD text: {formattedText}");
    }

    private void UpdateHUDDisplay()
    {
        if (radioSummaryTextField != null)
        {
            radioSummaryTextField.text = string.Join("\n", activeMessages.ToArray());
        }
        else
        {
            Debug.LogWarning("RadioSummaryTextField is not assigned in RadioSummaryUI!");
        }
    }
}
