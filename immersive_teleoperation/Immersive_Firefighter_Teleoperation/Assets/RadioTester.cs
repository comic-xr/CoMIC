using UnityEngine;
using UnityEngine.InputSystem;
using System.Collections;

public class RadioTester : MonoBehaviour
{
    public RadioFilterEngine filterEngine;

    public SimpleLLM llm;

    [Header("Test Controls")]
    public bool playSimulationOnStart = true;
    public Key triggerKey = Key.Space;

    private Coroutine runningSimulation;

    void Awake()
    {
        if (filterEngine == null)
        {
            filterEngine = GetComponent<RadioFilterEngine>();
        }
    }

    void Start()
    {
        if (filterEngine == null)
        {
            Debug.LogError("RadioTester has no RadioFilterEngine assigned.");
            return;
        }

        if (playSimulationOnStart)
        {
            StartSimulation();
        }
    }

    void Update()
    {
        // Press the configured key to trigger the radio chatter sequence.
        if (Keyboard.current != null && Keyboard.current[triggerKey].wasPressedThisFrame)
        {
            StartSimulation();
        }
    }

    public void StartSimulation()
    {
        if (runningSimulation != null)
        {
            StopCoroutine(runningSimulation);
        }

        runningSimulation = StartCoroutine(SimulateRadioChatter());
    }

    IEnumerator SimulateRadioChatter()
    {
        Debug.Log("--- Starting Radio Chatter Simulation ---");

        // Message 1: Irrelevant chatter (Will be filtered out)
        yield return new WaitForSeconds(0.5f);
        SendMsg("Engine 2", "Engine 2", "Floor 2", "Taking a coffee break in the stairwell.", UrgencyLevel.Routine);

        // Message 2: Nearby warning (Should appear on HUD)
        yield return new WaitForSeconds(1.5f);
        SendMsg("Command", "Engine 1", "Room 3", "Check water pressure in Room 3 immediately.", UrgencyLevel.Warning);

        // Message 3: Distant clutter (Will be filtered out)
        yield return new WaitForSeconds(1.0f);
        SendMsg("Ladder 2", "Ladder 2", "Floor 4", "Ventilation complete on Floor 4, sector clear.", UrgencyLevel.Routine);

        // Message 4: Another irrelevant message
        yield return new WaitForSeconds(1.2f);
        SendMsg("Medic 1", "Medic 1", "Staging", "Staging area secured, awaiting casualties.", UrgencyLevel.Routine);

        // Message 5: Emergency broadcast (Will ALWAYS break through)
        yield return new WaitForSeconds(0.8f);
        SendMsg("Ladder 4", "AllUnits", "Roof", "MAYDAY! Roof collapse imminent! Evacuate immediately!", UrgencyLevel.Emergency);

        // Message 6: Nearby warning
        yield return new WaitForSeconds(2.0f);
        SendMsg("Chief", "Engine 1", "Room 3", "Report status on Room 3 suppression.", UrgencyLevel.Warning);

        // Message 7: Final piece of distant noise
        yield return new WaitForSeconds(1.5f);
        SendMsg("Engine 3", "Engine 3", "Floor 1", "Securing water supply from hydrant B.", UrgencyLevel.Routine);

        Debug.Log("--- Simulation Complete ---");
        runningSimulation = null;
    }

    void SendMsg(string sender, string target, string zone, string content, UrgencyLevel urgency)
    {
        RadioMessage msg = new RadioMessage();
        msg.senderUnit = sender;
        msg.targetUnit = target;
        msg.locationZone = zone;
        msg.messageContent = content;
        msg.urgency = urgency;

        if (filterEngine != null)
        {
            Debug.Log($"RadioTester sent: [{sender}] -> [{target}] {urgency} at {zone}: {content}");
            filterEngine.ReceiveRawMessage(msg);

            if (llm != null)
            {
                llm.SendMessageToLLM(msg);
            }
            else
            {
                Debug.LogWarning("SimpleLLM is not assigned in RadioTester!");
            }
        }
        else
        {
            Debug.LogError("RadioTester could not send message because Filter Engine is missing.");
        }
    }
}
