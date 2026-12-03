using System.Collections;
using Unity.XR.CoreUtils;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.XR;
using UnityEngine.XR.Interaction.Toolkit;
using Object = UnityEngine.Object;

namespace ProactiveVLM
{
    /// <summary>
    /// Builds the Space when the Space scene starts: an XR rig and a light, then the Charts for <c>--dataset</c>, then
    /// the session's log, which follows the head, logs what the User does with each hand and captures their view; and,
    /// under <c>--condition proactive</c>, once the agent's sidecar has answered, the link posting it each Help-Needed
    /// Moment's request, with the Chart Projections it carries rendered for it, and the Offer Cards it answers with,
    /// shown above the faced Chart, which A accepts, and the agent works on in steps, ending in a Finding on the Chart.
    /// Full VR, no passthrough: the camera clears to an opaque near-white.
    /// </summary>
    public sealed class SpaceBootstrap : MonoBehaviour
    {
        /// <summary>DXR's Chart prefab, which isn't under Resources, so the scene holds it.</summary>
        [SerializeField] private GameObject chartPrefab;

        private IEnumerator Start()
        {
            new GameObject("XR Interaction Manager").AddComponent<XRInteractionManager>();
            // The rig comes first: DXR's tooltips and GUI look for the main camera while a Chart builds.
            var (head, leftRay, rightRay, dismissCard, acceptCard) = CreateRig();
            CreateLight();
            var space = SpaceCharts.Open(chartPrefab);
            // Only a Space that opened is a session.
            if (space == null) yield break;
            var log = SessionLog.Prepare(space);
            var settings = SpaceLaunch.Session;
            // The model the sidecar calls, which session.json records; none under none.
            string model = null;
            if (settings.CallsSidecar)
            {
                // A Space whose sidecar doesn't answer never opens, so no study session silently runs without its
                // agent. Under none nothing changes.
                string error = null;
                yield return SidecarLink.Check(settings.SidecarUrl, log.Folder, settings.Condition, e => error = e,
                    m => model = m);
                if (error != null)
                {
                    Destroy(log.gameObject);
                    SpaceCharts.Close(space, error);
                    yield break;
                }
            }

            log.Begin(model);
            HeadTracker.Begin(log, space, head);
            HandLog.Begin(log, space.IdentifierFields, leftRay, rightRay);
            var capture = ViewCapture.Begin(log, head.GetComponent<Camera>());
            if (!settings.CallsSidecar) yield break;
            var projections = ChartProjections.Begin(log, space);
            var link = SidecarLink.Begin(log, capture, projections, settings.SidecarUrl);
            var cards = CardView.Begin(log, link, space, head, leftRay, rightRay, dismissCard);
            AgentSteps.Begin(log, link, cards, projections, FindingView.Begin(space, head),
                ChartTurns.Begin(log, space, head), acceptCard, settings.SidecarUrl);
        }

        /// <returns>
        /// The head, the camera the headset moves; the left and right controllers' rays; and B and A on the right
        /// controller, which dismiss an Offer Card and accept it, not yet enabled.
        /// </returns>
        private static (Transform Head, XRRayInteractor LeftRay, XRRayInteractor RightRay, InputAction DismissCard,
            InputAction AcceptCard) CreateRig()
        {
            // Inactive until configured so XROrigin's Awake sees its camera and floor offset, and the
            // controllers enable their input actions only once those are assigned.
            var originGo = new GameObject("XR Origin");
            originGo.SetActive(false);
            var origin = originGo.AddComponent<XROrigin>();

            var offset = new GameObject("Camera Offset");
            offset.transform.SetParent(origin.transform, false);

            var cameraGo = new GameObject("Main Camera") { tag = "MainCamera" };
            cameraGo.transform.SetParent(offset.transform, false);
            var camera = cameraGo.AddComponent<Camera>();
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = SpaceColors.Background;
            camera.nearClipPlane = 0.05f;
            // Replaces the listener on the scene camera destroyed below.
            cameraGo.AddComponent<AudioListener>();
            // Added from code, the driver has no bindings, so the camera would never move off the origin.
            var head = cameraGo.AddComponent<TrackedPoseDriver>();
            head.positionInput = Action("Position", InputActionType.Value, "Vector3", "<XRHMD>/centerEyePosition");
            head.rotationInput = Action("Rotation", InputActionType.Value, "Quaternion", "<XRHMD>/centerEyeRotation");
            head.trackingStateInput = Action("Tracking State", InputActionType.Value, "Integer", "<XRHMD>/trackingState");

            var leftRay = CreateController(offset.transform, "LeftHand");
            var rightRay = CreateController(offset.transform, "RightHand");
            // B dismisses an Offer Card, and A accepts it.
            // The trigger stays unbound, and the grip grabs.
            var dismissCard = new InputAction("Dismiss Card", InputActionType.Button,
                "<XRController>{RightHand}/{SecondaryButton}");
            var acceptCard = new InputAction("Accept Card", InputActionType.Button,
                "<XRController>{RightHand}/{PrimaryButton}");

            origin.Camera = camera;
            origin.CameraFloorOffsetObject = offset;
            originGo.SetActive(true);
            // Set once active: the setter may start a retry coroutine, which an inactive object can't run.
            origin.RequestedTrackingOriginMode = XROrigin.TrackingOriginMode.Floor;
            // Created after the origin is active: the locomotion system looks the origin up when it wakes.
            CreateSnapTurn(origin.transform);

            // Remove the scene's default camera so only the XR camera renders.
            foreach (var other in Object.FindObjectsByType<Camera>(FindObjectsSortMode.None))
                if (other != camera) Object.Destroy(other.gameObject);
            return (camera.transform, leftRay, rightRay, dismissCard, acceptCard);
        }

        /// <summary>
        /// A tracked controller with a ray that points at Marks and grabs with the grip button, and that can pulse.
        /// </summary>
        private static XRRayInteractor CreateController(Transform parent, string hand)
        {
            var go = new GameObject(hand + " Controller");
            go.transform.SetParent(parent, false);
            var device = "<XRController>{" + hand + "}";

            // The controller tracks the pointer pose and feeds the ray its select input.
            var controller = go.AddComponent<ActionBasedController>();
            controller.positionAction = Action("Position", InputActionType.Value, "Vector3", device + "/pointerPosition");
            controller.rotationAction = Action("Rotation", InputActionType.Value, "Quaternion", device + "/pointerRotation");
            controller.isTrackedAction = Action("Is Tracked", InputActionType.Button, "Button", device + "/isTracked");
            controller.trackingStateAction = Action("Tracking State", InputActionType.Value, "Integer", device + "/trackingState");
            controller.selectAction = Action("Select", InputActionType.Button, "Button", device + "/{GripButton}");
            controller.selectActionValue = Action("Select Value", InputActionType.Value, "Axis", device + "/{Grip}");
            // Haptic pulses go to the device this action's control is on; without it they go nowhere.
            controller.hapticDeviceAction = Action("Haptic Device", InputActionType.PassThrough, null, device + "/*");

            var ray = go.AddComponent<XRRayInteractor>();
            // The Space has no UI canvases yet, so the ray needs no XR UI input module.
            ray.enableUIInteraction = false;

            var line = go.AddComponent<XRInteractorLineVisual>();
            // Over a Mark the ray turns saturated blue, which reads against the near-white background where
            // XRI's default white wouldn't; over nothing it keeps XRI's red.
            line.validColorGradient = SolidGradient(SpaceColors.RayOverMark);
            // Sprites/Default is always included in builds and tints by the line visual's vertex colours.
            go.GetComponent<LineRenderer>().sharedMaterial = new Material(Shader.Find("Sprites/Default"));
            return ray;
        }

        /// <summary>Action-based snap turn on the right thumbstick only, for seated use. There is no teleport.</summary>
        private static void CreateSnapTurn(Transform origin)
        {
            var go = new GameObject("Locomotion");
            go.SetActive(false);
            go.transform.SetParent(origin, false);
            go.AddComponent<LocomotionSystem>();
            var snapTurn = go.AddComponent<ActionBasedSnapTurnProvider>();
            snapTurn.rightHandSnapTurnAction = Action("Snap Turn", InputActionType.Value, "Vector2",
                "<XRController>{RightHand}/{Primary2DAxis}");
            go.SetActive(true);
        }

        /// <summary>One opaque colour from the start of a line to its end.</summary>
        private static Gradient SolidGradient(Color color) => new Gradient
        {
            colorKeys = new[] { new GradientColorKey(color, 0f), new GradientColorKey(color, 1f) },
            alphaKeys = new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(1f, 1f) },
        };

        private static InputActionProperty Action(string name, InputActionType type, string controlType,
            string binding) =>
            new InputActionProperty(new InputAction(name, type, binding, expectedControlType: controlType));

        private static void CreateLight()
        {
            if (Object.FindAnyObjectByType<Light>() != null) return;
            var light = new GameObject("Directional Light").AddComponent<Light>();
            light.type = LightType.Directional;
            light.transform.rotation = Quaternion.Euler(50f, -30f, 0f);
        }
    }
}
