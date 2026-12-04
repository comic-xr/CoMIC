using UnityEngine;
public class FiregroundDigitalTwin : MonoBehaviour
{
    [Header("Fireground Telemetry")]
    [Range(0f, 100f)]
    public float fireIntensity = 35f;

    [Range(0f, 150f)]
    public float temperature = 45f;

    [Range(0f, 100f)]
    public float smokeLevel = 25f;

    [Header("Incident Status")]
    public int victimsReported = 1;
    public int firefightersInside = 2;
    public bool incidentActive = true;

    [Header("Simulation")]
    public bool simulateChanges = true;
    public float updateInterval = 1f;

    private float elapsed;
    private float phase;

    public string FireStatus =>
        fireIntensity >= 75f ? "CRITICAL" :
        fireIntensity >= 45f ? "WARNING" : "STABLE";

    void Update()
    {
        if (!incidentActive || !simulateChanges)
            return;

        elapsed += Time.deltaTime;

        if (elapsed < updateInterval)
            return;

        elapsed = 0f;
        phase += 0.15f;

        // Demo values only; replace with real data later.
        fireIntensity = Mathf.Clamp(
            35f + Mathf.Sin(phase) * 25f, 0f, 100f);

        temperature = Mathf.Lerp(
            25f, 120f, fireIntensity / 100f);

        smokeLevel = Mathf.Clamp(
            fireIntensity * 0.8f, 0f, 100f);
    }

    public void SetFiregroundData(
        float intensity,
        float temp,
        float smoke)
    {
        fireIntensity = Mathf.Clamp(intensity, 0f, 100f);
        temperature = Mathf.Clamp(temp, 0f, 150f);
        smokeLevel = Mathf.Clamp(smoke, 0f, 100f);
    }
}

