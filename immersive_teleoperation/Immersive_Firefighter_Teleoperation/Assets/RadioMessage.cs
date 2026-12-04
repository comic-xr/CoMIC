using System;

public enum UrgencyLevel { Routine, Warning, Emergency }

[System.Serializable]
public class RadioMessage
{
    public string senderUnit;      // e.g., "Engine 1", "Command"
    public string targetUnit;      // e.g., "Engine 1", "AllUnits"
    public string locationZone;    // e.g., "Room 3", "Floor 1"
    public string messageContent;  // e.g., "Heavy fire on east side"
    public UrgencyLevel urgency;   // Routine, Warning, Emergency
}