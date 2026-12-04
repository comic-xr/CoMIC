using UnityEngine;

public class RadioFilterEngine : MonoBehaviour
{
    [Header("Player Context")]
    public string playerUnit = "Engine 1";
    public string playerCurrentZone = "Room 3";

    [Header("UI Reference")]
    public RadioSummaryUI hudUI;

    // Simulate receiving an incoming raw radio message
    public void ReceiveRawMessage(RadioMessage msg)
    {
        if (EvaluateRelevance(msg))
        {
            Debug.Log($"RadioFilterEngine displayed: [{msg.senderUnit}] {msg.messageContent}");

            // Send to HUD if it passes the filter
            if (hudUI != null)
            {
                hudUI.AddSummaryMessage(msg);
            }
            else
            {
                Debug.LogWarning("RadioSummaryUI is not assigned in RadioFilterEngine!");
            }
        }
        else
        {
            Debug.Log($"RadioFilterEngine filtered out: [{msg.senderUnit}] {msg.messageContent}");
        }
    }

    private bool EvaluateRelevance(RadioMessage msg)
    {
        // Rule 1: Urgency Override (Emergencies always get through)
        if (msg.urgency == UrgencyLevel.Emergency)
        {
            return true;
        }

        // Rule 2: Role Check (Is it explicitly for us, or a broadcast?)
        bool isForUs = (msg.targetUnit == playerUnit || msg.targetUnit == "AllUnits");

        // Rule 3: Proximity Check (Is it happening in our zone?)
        bool isNearby = (msg.locationZone == playerCurrentZone);

        // Decision: Keep if it's for us OR if it's happening nearby (and at least a warning)
        if (isForUs || (isNearby && msg.urgency >= UrgencyLevel.Warning))
        {
            return true;
        }

        // Otherwise, filter it out as background radio clutter!
        return false;
    }
}
