using UnityEngine.InputSystem;
using UnityEngine;
using TMPro;
using UnityEngine.UI;

public class BottomBarSimulation : MonoBehaviour
{
    public TMP_Text temperatureText;
    public TMP_Text airText;
    public TMP_Text batteryText;
    public TMP_Text connectionText;
    public TMP_Text visibilityText;
    public TMP_Text smokeText;
    public TMP_Text hazardText;

    [Header("Location-Based Simulation")]
    public Transform firefighterCamera;
    public Transform fireSource;

    [Header("Hazard Simulation")]
    public Transform hazardSource;

    public float hazardWarningDistance = 4f;
    public float hazardDangerDistance = 2f;

    public float mediumDistance = 6f;
    public float dangerDistance = 3f;

    [Header("Temperature Simulation")]
    public float minimumTemperature = 90f;
    public float maximumTemperature = 210f;
    public float temperatureRange = 8f;

    [Header("Connection Simulation")]
    public Transform signalSource;
    public float weakSignalDistance = 4f;
    public float offlineDistance = 7f;


    [Header("Air and Battery Simulation")]
    public float startingAir = 100f;
    public float startingBattery = 100f;

    public float airDrainPerMinute = 5f;
    public float batteryDrainPerMinute = 2f;

    private float currentAir;
    private float currentBattery;


    
    
    void Start()
    {
        currentAir = startingAir;
        currentBattery = startingBattery;
        StartCoroutine(ConnectWorldMarkers());
    }

    System.Collections.IEnumerator ConnectWorldMarkers()
    {
        // Wait for the life-size building to be created
        yield return null;

        FiregroundTwinWorld fireground =
            FindAnyObjectByType<FiregroundTwinWorld>();

        if (fireground == null)
        {
            Debug.LogError("FiregroundTwinWorld not found!");
            yield break;
        }

        fireSource = fireground.transform.Find("FireMarker");
        hazardSource = fireground.transform.Find("HazardMarker");

        if (fireSource == null || hazardSource == null)
        {
            Debug.LogError("Full-size fire or hazard marker not found!");
            yield break;
        }

        Debug.Log("HUD connected to life-size fire and hazard markers!");

        UpdateSimulation();
    }


    void Update()
    {
        currentAir = Mathf.Max(
            0f,
            currentAir - airDrainPerMinute * Time.deltaTime / 60f
        );

        currentBattery = Mathf.Max(
            0f,
            currentBattery - batteryDrainPerMinute * Time.deltaTime / 60f
        );
        UpdateSimulation();
    }

    
    void UpdateSimulation()
    {
        // Make sure the firefighter camera and fire marker exist
        if (firefighterCamera == null || fireSource == null)
            return;

        // Get the firefighter's horizontal position
        Vector2 firefighterPosition = new Vector2(
            firefighterCamera.position.x,
            firefighterCamera.position.z
        );

        // Get the fire's horizontal position
        Vector2 firePosition = new Vector2(
            fireSource.position.x,
            fireSource.position.z
        );

        // Calculate distance between firefighter and fire
        float distance = Vector2.Distance(
            firefighterPosition,
            firePosition
        );

        // Determine environment stage based on fire proximity
        int stage;

        if (distance <= dangerDistance)
            stage = 3;
        else if (distance <= mediumDistance)
            stage = 2;
        else
            stage = 1;

        // Update bottom bar, smoke, and visibility
        UpdateBar(stage);


        if (airText != null)
        {
            airText.text = FormatText(
                "AIR",
                $"{Mathf.CeilToInt(currentAir)}%"
            );
        }

        if (batteryText != null)
        {
            batteryText.text = FormatText(
                "BATTERY",
                $"{Mathf.CeilToInt(currentBattery)}%"
            );
        }


        // Gradually increase temperature near the fire
        float proximity = 1f - Mathf.Clamp01(
            distance / temperatureRange
        );

        float temperature = Mathf.Lerp(
            minimumTemperature,
            maximumTemperature,
            proximity
        );

        if (temperatureText != null)
        {
            temperatureText.text = FormatText(
                "TEMP",
                $"{Mathf.RoundToInt(temperature)}°F"
            );
        }


        // Calculate distance to the hazard marker
        float hazardDistance = float.PositiveInfinity;

        if (hazardSource != null)
        {
            Vector2 hazardPosition = new Vector2(
                hazardSource.position.x,
                hazardSource.position.z
            );

            hazardDistance = Vector2.Distance(
                firefighterPosition,
                hazardPosition
            );
        }
        
        if (hazardText != null)
        {
            bool fireNear = distance <= mediumDistance;
            bool fireDanger = distance <= dangerDistance;

            bool otherHazardNear =
                hazardDistance <= hazardWarningDistance;

            bool otherHazardDanger =
                hazardDistance <= hazardDangerDistance;

            string hazard;

            if (fireDanger && otherHazardDanger)
                hazard = "MULTIPLE HAZARDS";
            else if (fireDanger)
                hazard = "FIRE DANGER";
            else if (otherHazardDanger)
                hazard = "HAZARD DANGER";
            else if (fireNear && otherHazardNear)
                hazard = "MULTIPLE HAZARDS";
            else if (fireNear)
                hazard = "FIRE NEARBY";
            else if (otherHazardNear)
                hazard = "HAZARD NEARBY";
            else
                hazard = "NONE";

            hazardText.text = FormatText("HAZARD", hazard);
        }


        // Simulate signal strength based on robot location
        if (signalSource != null && connectionText != null)
        {
            Vector2 signalPosition = new Vector2(
                signalSource.position.x,
                signalSource.position.z
            );

            float signalDistance = Vector2.Distance(
                firefighterPosition,
                signalPosition
            );

            string connection;

            if (signalDistance >= offlineDistance)
                connection = "OFFLINE";
            else if (signalDistance >= weakSignalDistance)
                connection = "WEAK";
            else
                connection = "ONLINE";

            connectionText.text = FormatText(
                "CONNECTION",
                connection
            );
        }


    }


    void UpdateBar(int stage){

        // Environment readings based on distance from fire
        string visibility;
        string smoke;

        if (stage == 1)
        {
            visibility = "HIGH";
            smoke = "LOW";
        }
        else if (stage == 2)
        {
            visibility = "LOW";
            smoke = "MODERATE";
        }
        else
        {
            visibility = "VERY LOW";
            smoke = "HIGH";
        }

        // These fields exist only in the Detailed UI
        if (visibilityText != null)
            visibilityText.text = FormatText("VISIBILITY", visibility);

        if (smokeText != null)
            smokeText.text = FormatText("SMOKE", smoke);
        
    }

    void SetValues(string temp, string air, string battery, string connection){
        temperatureText.text = FormatText("TEMP", temp);
        airText.text = FormatText("AIR", air);
        batteryText.text = FormatText("BATTERY", battery);
        connectionText.text = FormatText("CONNECTION", connection);
    }

    string FormatText(string label, string value){
        return $"<size=16><color=#B4C0CB>{label}</color></size>\n<size=26>{value}</size>";
    }
}
