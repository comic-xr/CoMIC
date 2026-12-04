using UnityEngine;
using TMPro;

public class TwinDashboardUI : MonoBehaviour
{
    public FiregroundDigitalTwin twin;

    public TMP_Text fireText;
    public TMP_Text temperatureText;
    public TMP_Text smokeText;
    public TMP_Text statusText;

    void Update()
    {
        if (twin == null)
            return;

        if (fireText != null)
            fireText.text =
                $"Fire: {twin.fireIntensity:F0}%";

        if (temperatureText != null)
            temperatureText.text =
                $"Temperature: {twin.temperature:F1} C";

        if (smokeText != null)
            smokeText.text =
                $"Smoke: {twin.smokeLevel:F0}%";

        if (statusText != null)
            statusText.text =
                $"Status: {twin.FireStatus}";
    }
}

