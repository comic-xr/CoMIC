// using System.Collections;
// using System.Collections.Generic;

// using UnityEngine;
// using UnityEngine.UI;
// using TMPro;

// public class XRArrowGuidance : MonoBehaviour
// {
//     [Header("XR Camera")]
//     public Transform headCamera;

//     [Header("Victim Navigation")]
//     public Transform firegroundWorld;

//     [Header("Pre-programmed Route")]
//     public Transform[] waypoints;
//     public string[] instructions;
//     public float arrivalDistance = 1.2f;

//     [Header("Arrow Placement")]
//     public float distanceFromHead = 1.2f;
//     public float verticalOffset = -0.12f;

//     [Header("Optional UI")]
//     public TMP_Text instructionText;


//     [Header("Detailed HUD Navigation")]
//     public Image hudArrow;
//     public TMP_Text hudDirectionText;
//     public TMP_Text hudDestinationText;

//     public Sprite arrowUp;
//     public Sprite arrowUpRight;
//     public Sprite arrowRight;
//     public Sprite arrowDownRight;
//     public Sprite arrowDown;
//     public Sprite arrowDownLeft;
//     public Sprite arrowLeft;
//     public Sprite arrowUpLeft;


//     private Transform arrowRoot;
//     private int currentWaypoint;
//     private bool routeComplete;
//     private bool routeReady;

    
//     void Start()
//     {
//         if (headCamera == null && Camera.main != null)
//             headCamera = Camera.main.transform;

//         if (headCamera == null)
//         {
//             Debug.LogError("XRArrowGuidance: Assign the XR camera.");
//             enabled = false;
//             return;
//         }

//         CreateArrow();

//         StartCoroutine(FindVictim());
//     }

    
//     IEnumerator FindVictim()
//     {
//         if (firegroundWorld == null)
//         {
//             Debug.LogError("FiregroundWorld is not assigned!");
//             yield break;
//         }

//         Transform victim = null;

//         // Wait until the building creates the victim marker
//         while (victim == null)
//         {
//             victim = firegroundWorld.Find("VictimMarker");

//             if (victim == null)
//                 yield return null;
//         }

//         // Set victim as our only destination
//         waypoints = new Transform[] { victim };
//         instructions = new string[] { "FIND VICTIM" };

//         currentWaypoint = 0;
//         routeComplete = false;
//         routeReady = true;

//         Debug.Log("Victim navigation is ready!");
//     }

    
//     void LateUpdate()
//     {

        

//         if (headCamera == null || !routeReady || routeComplete)
//             return;

//         if (waypoints == null ||
//             currentWaypoint >= waypoints.Length)
//         {
//             CompleteRoute();
//             return;
//         }

//         Transform target = waypoints[currentWaypoint];

//         if (target == null)
//             return;

//         // Get positions on the horizontal plane
//         Vector3 cameraPosition = headCamera.position;
//         Vector3 targetPosition = target.position;

//         Vector3 directionToTarget = targetPosition - cameraPosition;
//         directionToTarget.y = 0f;

//         // Check if the robot reached the destination
//         if (directionToTarget.magnitude <= arrivalDistance)
//         {
//             currentWaypoint++;

//             if (currentWaypoint >= waypoints.Length)
//             {
//                 CompleteRoute();
//                 return;
//             }

//             target = waypoints[currentWaypoint];
//             directionToTarget = target.position - cameraPosition;
//             directionToTarget.y = 0f;
//         }

//         // Get the direction the headset is facing
//         Vector3 forward = headCamera.forward;
//         forward.y = 0f;

//         if (forward.sqrMagnitude < 0.001f)
//             return;

//         forward.Normalize();
//         directionToTarget.Normalize();

//         // Calculate direction relative to headset rotation
//         // Positive = right, negative = left
//         float angle = Vector3.SignedAngle(
//             forward,
//             directionToTarget,
//             Vector3.up
//         );

//         // Update the existing HUD arrows and text
//         UpdateHUDNavigation(angle);

//         // Update the hidden 3D arrow if present
//         if (arrowRoot != null)
//         {
//             arrowRoot.localPosition = new Vector3(
//                 0f, verticalOffset, distanceFromHead
//             );

//             arrowRoot.localRotation =
//                 Quaternion.Euler(0f, angle, 0f);
//         }
//     }


//     void CreateArrow()
//     {
//         GameObject root = new GameObject("GuidanceArrow");
//         arrowRoot = root.transform;

//         arrowRoot.SetParent(headCamera, false);

//         Material mat = CreateArrowMaterial();

//         // Shaft points along local +Z.
//         CreatePart(
//             "ArrowShaft",
//             new Vector3(0f, 0f, 0f),
//             new Vector3(0.055f, 0.055f, 0.34f),
//             Vector3.zero, mat
//         );

//         // Two diagonal pieces form the arrowhead.
//         CreatePart(
//             "ArrowHeadLeft",
//             new Vector3(-0.105f, 0f, 0.13f),
//             new Vector3(0.045f, 0.045f, 0.24f),
//             new Vector3(0f, -45f, 0f), mat
//         );

//         CreatePart(
//             "ArrowHeadRight",
//             new Vector3(0.105f, 0f, 0.13f),
//             new Vector3(0.045f, 0.045f, 0.24f),
//             new Vector3(0f, 45f, 0f), mat
//         );


//         foreach (Renderer renderer in
//                 arrowRoot.GetComponentsInChildren<Renderer>())
//         {
//             renderer.enabled = false;
//         }

//     }


//     void UpdateHUDNavigation(float angle)
//     {
//         if (hudArrow == null ||
//             hudDirectionText == null ||
//             hudDestinationText == null)
//             return;

//         Sprite selectedArrow;
//         string direction;

//         if (angle >= -22.5f && angle < 22.5f)
//         {
//             selectedArrow = arrowUp;
//             direction = "GO STRAIGHT";
//         }
//         else if (angle >= 22.5f && angle < 67.5f)
//         {
//             selectedArrow = arrowUpRight;
//             direction = "SLIGHT RIGHT";
//         }
//         else if (angle >= 67.5f && angle < 112.5f)
//         {
//             selectedArrow = arrowRight;
//             direction = "TURN RIGHT";
//         }
//         else if (angle >= 112.5f && angle < 157.5f)
//         {
//             selectedArrow = arrowDownRight;
//             direction = "TURN BACK RIGHT";
//         }
//         else if (angle >= -67.5f && angle < -22.5f)
//         {
//             selectedArrow = arrowUpLeft;
//             direction = "SLIGHT LEFT";
//         }
//         else if (angle >= -112.5f && angle < -67.5f)
//         {
//             selectedArrow = arrowLeft;
//             direction = "TURN LEFT";
//         }
//         else if (angle >= -157.5f && angle < -112.5f)
//         {
//             selectedArrow = arrowDownLeft;
//             direction = "TURN BACK LEFT";
//         }
//         else
//         {
//             selectedArrow = arrowDown;
//             direction = "TURN AROUND";
//         }

//         if (selectedArrow != null)
//             hudArrow.sprite = selectedArrow;

//         hudDirectionText.text = direction;

//         if (instructions != null &&
//             currentWaypoint < instructions.Length &&
//             !string.IsNullOrEmpty(instructions[currentWaypoint]))
//         {
//             hudDestinationText.text = instructions[currentWaypoint];
//         }
//         else
//         {
//             hudDestinationText.text =
//                 $"WAYPOINT {currentWaypoint + 1}";
//         }
//     }


//     Material CreateArrowMaterial()
//     {
//         Shader shader = Shader.Find("Universal Render Pipeline/Unlit");

//         if (shader == null)
//             shader = Shader.Find("Unlit/Color");

//         if (shader == null)
//             shader = Shader.Find("Standard");

//         Material mat = new Material(shader);
//         mat.color = new Color(0.1f, 1f, 0.3f);
//         return mat;
//     }

//     void CreatePart(
//         string partName,
//         Vector3 localPosition,
//         Vector3 scale,
//         Vector3 localRotation,
//         Material material)
//     {
//         GameObject part = GameObject.CreatePrimitive(
//             PrimitiveType.Cube
//         );

//         part.name = partName;
//         part.transform.SetParent(arrowRoot, false);
//         part.transform.localPosition = localPosition;
//         part.transform.localScale = scale;
//         part.transform.localEulerAngles = localRotation;

//         Collider col = part.GetComponent<Collider>();
//         if (col != null)
//             Destroy(col);

//         part.GetComponent<Renderer>().material = material;
//     }

//     void UpdateInstruction()
//     {
//         if (instructionText == null)
//             return;

//         if (instructions != null &&
//             currentWaypoint < instructions.Length &&
//             !string.IsNullOrEmpty(instructions[currentWaypoint]))
//         {
//             instructionText.text =
//                 instructions[currentWaypoint];
//         }
//         else
//         {
//             instructionText.text =
//                 $"Proceed to waypoint {currentWaypoint + 1}";
//         }
//     }

//     void CompleteRoute()
//     {
//         if (routeComplete)
//             return;

//         routeComplete = true;

//         if (arrowRoot != null)
//             arrowRoot.gameObject.SetActive(false);

//         if (instructionText != null)
//             instructionText.text = "Victim located";

//         Debug.Log("XR guidance route complete.");

//         if (hudArrow != null)
//             hudArrow.enabled = false;

//         if (hudDirectionText != null)
//             hudDirectionText.text = "VICTIM LOCATED";

//         if (hudDestinationText != null)
//             hudDestinationText.text = "";
//             }
// }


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

        // Get headset-facing direction
        Vector3 forward = headCamera.forward;
        forward.y = 0f;

        if (forward.sqrMagnitude < 0.0001f)
            return;

        // Positive angle = right
        // Negative angle = left
        float angle = Vector3.SignedAngle(
            forward,
            toVictim,
            Vector3.up
        );

        UpdateHUDNavigation(angle);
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