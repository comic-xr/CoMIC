using UnityEngine;
using UnityEngine.UI;
using TMPro;

public class XRArrowGuidance : MonoBehaviour
{
    [Header("XR Camera")]
    public Transform headCamera;

    [Header("Victim Navigation")]
    public Transform firegroundWorld;
    public float arrivalDistance = 1.2f;

    [Header("Optional UI")]
    public TMP_Text instructionText;

    [Header("Detailed HUD Navigation")]
    public Image hudArrow;
    public TMP_Text hudDirectionText;
    public TMP_Text hudDestinationText;

    [Header("Direction Sprites")]
    public Sprite arrowUp;
    public Sprite arrowUpRight;
    public Sprite arrowRight;
    public Sprite arrowDownRight;
    public Sprite arrowDown;
    public Sprite arrowDownLeft;
    public Sprite arrowLeft;
    public Sprite arrowUpLeft;

    private Transform victim;
    private bool routeComplete;
    private bool routeReady;

    private readonly UnityEngine.AI.NavMeshPath navPath =
        new UnityEngine.AI.NavMeshPath();
    private bool navPathAvailable;
    private float nextPathRefresh;

    private void Start()
    {
        if (headCamera == null && Camera.main != null)
            headCamera = Camera.main.transform;

        // Prevent old text from appearing as live navigation
        SetStatus("SEARCHING FOR VICTIM");

        if (hudArrow != null)
            hudArrow.enabled = false;
    }

    private void LateUpdate()
    {
        // Keep searching until the runtime-generated
        // fireground and victim marker are available
        if (!routeReady)
        {
            TryFindVictim();

            if (!routeReady)
                return;
        }

        if (headCamera == null)
        {
            if (Camera.main != null)
                headCamera = Camera.main.transform;

            if (headCamera == null)
            {
                SetStatus("CAMERA NOT FOUND");
                return;
            }
        }

        if (routeComplete)
            return;

        if (victim == null)
        {
            routeReady = false;

            SetStatus("SEARCHING FOR VICTIM");

            if (hudArrow != null)
                hudArrow.enabled = false;

            return;
        }

        // Calculate horizontal direction to victim
        Vector3 toVictim =
            victim.position - headCamera.position;

        toVictim.y = 0f;

        // Check whether the victim has been reached
        if (toVictim.magnitude <= arrivalDistance)
        {
            CompleteRoute();
            return;
        }

        // Use the first remaining corner of a NavMesh route.
        // If no valid route exists, keep the existing direct-victim behavior.
        Vector3 navigationDirection =
            GetNavigationDirection(toVictim);

        // Get headset-facing direction
        Vector3 forward = headCamera.forward;
        forward.y = 0f;

        if (forward.sqrMagnitude < 0.0001f)
            return;

        // Positive angle = right
        // Negative angle = left
        float angle = Vector3.SignedAngle(
            forward,
            navigationDirection,
            Vector3.up
        );

        UpdateHUDNavigation(angle);
    }

    private Vector3 GetNavigationDirection(Vector3 fallbackDirection)
    {
        if (Time.time >= nextPathRefresh)
            RefreshNavPath();

        if (!navPathAvailable)
            return fallbackDirection;

        Vector3 headPosition = headCamera.position;

        foreach (Vector3 corner in navPath.corners)
        {
            Vector3 toCorner = corner - headPosition;
            toCorner.y = 0f;

            if (toCorner.magnitude > 0.35f)
                return toCorner.normalized;
        }

        return fallbackDirection;
    }

    private void RefreshNavPath()
    {
        nextPathRefresh = Time.time + 0.5f;
        navPathAvailable = false;

        if (UnityEngine.AI.NavMesh.SamplePosition(
                headCamera.position,
                out UnityEngine.AI.NavMeshHit startHit,
                3f,
                UnityEngine.AI.NavMesh.AllAreas)
            && UnityEngine.AI.NavMesh.SamplePosition(
                victim.position,
                out UnityEngine.AI.NavMeshHit goalHit,
                3f,
                UnityEngine.AI.NavMesh.AllAreas)
            && UnityEngine.AI.NavMesh.CalculatePath(
                startHit.position,
                goalHit.position,
                UnityEngine.AI.NavMesh.AllAreas,
                navPath)
            && navPath.status == UnityEngine.AI.NavMeshPathStatus.PathComplete)
        {
            navPathAvailable = navPath.corners.Length > 1;
        }
    }

    private void TryFindVictim()
    {
        // Find the fireground automatically
        // if its Inspector reference is missing
        if (firegroundWorld == null)
        {
            FiregroundTwinWorld world =
                FindAnyObjectByType<FiregroundTwinWorld>();

            if (world != null)
                firegroundWorld = world.transform;
        }

        if (firegroundWorld == null)
        {
            SetStatus("SEARCHING FOR FIREGROUND");
            return;
        }

        // Search all children, including nested
        // and inactive runtime-generated objects
        foreach (Transform child in
            firegroundWorld.GetComponentsInChildren<Transform>(true))
        {
            if (child != firegroundWorld &&
                child.name == "VictimMarker")
            {
                victim = child;
                routeReady = true;
                routeComplete = false;

                if (hudArrow != null)
                    hudArrow.enabled = true;

                if (hudDestinationText != null)
                    hudDestinationText.text = "FIND VICTIM";

                if (instructionText != null)
                    instructionText.text = "FIND VICTIM";

                Debug.Log(
                    "XRArrowGuidance: VictimMarker found; navigation ready."
                );

                return;
            }
        }

        SetStatus("SEARCHING FOR VICTIM");
    }

    private void SetStatus(string message)
    {
        if (hudDirectionText != null)
            hudDirectionText.text = message;

        if (hudDestinationText != null)
            hudDestinationText.text = "FIND VICTIM";
    }

    private void UpdateHUDNavigation(float angle)
    {
        Sprite selectedArrow;
        string direction;

        if (angle >= -22.5f && angle < 22.5f)
        {
            selectedArrow = arrowUp;
            direction = "GO STRAIGHT";
        }
        else if (angle >= 22.5f && angle < 67.5f)
        {
            selectedArrow = arrowUpRight;
            direction = "SLIGHT RIGHT";
        }
        else if (angle >= 67.5f && angle < 112.5f)
        {
            selectedArrow = arrowRight;
            direction = "TURN RIGHT";
        }
        else if (angle >= 112.5f && angle < 157.5f)
        {
            selectedArrow = arrowDownRight;
            direction = "TURN BACK RIGHT";
        }
        else if (angle >= -67.5f && angle < -22.5f)
        {
            selectedArrow = arrowUpLeft;
            direction = "SLIGHT LEFT";
        }
        else if (angle >= -112.5f && angle < -67.5f)
        {
            selectedArrow = arrowLeft;
            direction = "TURN LEFT";
        }
        else if (angle >= -157.5f && angle < -112.5f)
        {
            selectedArrow = arrowDownLeft;
            direction = "TURN BACK LEFT";
        }
        else
        {
            selectedArrow = arrowDown;
            direction = "TURN AROUND";
        }

        // Update arrow sprite
        if (hudArrow != null)
        {
            hudArrow.enabled = true;

            if (selectedArrow != null)
                hudArrow.sprite = selectedArrow;
        }

        // Update navigation text
        if (hudDirectionText != null)
            hudDirectionText.text = direction;

        if (hudDestinationText != null)
            hudDestinationText.text = "FIND VICTIM";

        if (instructionText != null)
            instructionText.text = "FIND VICTIM";
    }

    private void CompleteRoute()
    {
        routeComplete = true;

        if (hudArrow != null)
            hudArrow.enabled = false;

        if (hudDirectionText != null)
            hudDirectionText.text = "VICTIM LOCATED";

        if (hudDestinationText != null)
            hudDestinationText.text = "";

        if (instructionText != null)
            instructionText.text = "Victim located";

        Debug.Log("XRArrowGuidance: Victim located.");
    }
}