using UnityEngine;

public class FiregroundVisuals : MonoBehaviour
{
    public FiregroundDigitalTwin twin;

    [Header("Room Visuals")]
    public Renderer affectedRoom;
    public Renderer fireMarker;

    [Header("Fire Effect")]
    public ParticleSystem fireParticles;

    private Material roomMaterial;
    private Material fireMaterial;

    void Start()
    {
        if (affectedRoom != null)
            roomMaterial = affectedRoom.material;

        if (fireMarker != null)
            fireMaterial = fireMarker.material;
    }

    void Update()
    {
        if (twin == null)
            return;

        float intensity = Mathf.Clamp01(
            twin.fireIntensity / 100f
        );

        // Dark gray to orange-red as intensity increases.
        Color hazardColor = Color.Lerp(
            new Color(0.35f, 0.35f, 0.35f),
            new Color(1f, 0.12f, 0.015f),
            intensity
        );

        if (roomMaterial != null)
            roomMaterial.color = hazardColor;

        if (fireMaterial != null)
            fireMaterial.color = hazardColor;

        if (fireParticles != null)
        {
            var emission =
                fireParticles.emission;

            emission.rateOverTime =
                Mathf.Lerp(5f, 60f, intensity);

            var main = fireParticles.main;

            main.startSize =
                Mathf.Lerp(0.15f, 0.6f, intensity);
        }
    }
}
