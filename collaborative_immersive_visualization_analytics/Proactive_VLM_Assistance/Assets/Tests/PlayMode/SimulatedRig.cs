using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.InputSystem.XR;
using UnityEngine.SceneManagement;
using UnityEngine.XR.OpenXR.Input;
using PoseControl = UnityEngine.XR.OpenXR.Input.PoseControl;
using Object = UnityEngine.Object;
using TouchController = UnityEngine.XR.OpenXR.Features.Interactions.OculusTouchControllerProfile.OculusTouchController;

namespace ProactiveVLM.Tests
{
    /// <summary>A button on a Touch controller. A and B are on the right controller, X and Y on the left.</summary>
    public enum TouchButton
    {
        Trigger,
        Grip,
        A,
        B,
        X,
        Y,
    }

    /// <summary>
    /// A simulated Quest 2 headset and pair of Oculus Touch controllers that a PlayMode test drives in place of the
    /// real ones. The Space's own rig binds to them unchanged, through the same Input System device usages as on the
    /// headset (<c>&lt;XRHMD&gt;</c> for the head, <c>&lt;XRController&gt;{LeftHand}</c> and <c>{RightHand}</c> for
    /// the hands), so what a test does goes through the controller's pose, the ray's raycast, XRI's hover and select,
    /// and DXR's tooltip, as the User's hands would.
    /// </summary>
    /// <remarks>
    /// <para>
    /// Connect it in a test's <c>[SetUp]</c>, before the Space opens: it puts the Input System into a test state
    /// with no device but these, so the machine's own headset or mouse can't interfere. Disconnect it in the
    /// <c>[UnityTearDown]</c>, once the session's captures are saved, which closes the Space and gives the Input
    /// System back.
    /// </para>
    /// <para>
    /// The User stands at <see cref="StartingPlace"/>, eyes <see cref="EyeHeight"/> above the floor, facing straight
    /// ahead (+z), the middle of the Charts' arc, and holds each controller a little ahead of and below the head, to
    /// its side. Each hand's ray stays aimed at what it was last aimed at, a point or nothing, as the User walks and
    /// turns. Every place is a Unity world position, as the Charts' transforms give them. Each move returns once the
    /// Space's rig has followed it and a physics step and a frame have passed, so whatever XRI, DXR and the session
    /// log do in response has been done; a move the rig doesn't follow fails the test.
    /// </para>
    /// </remarks>
    public sealed class SimulatedRig
    {
        /// <summary>Where the User stands when the Space opens: the middle of the Charts' arc, on the floor.</summary>
        public static readonly Vector3 StartingPlace = Vector3.zero;

        /// <summary>How high the User's eyes are above the floor, unless they crouch or stretch.</summary>
        public const float EyeHeight = 1.6f;

        /// <summary>Where each hand holds its controller from the head, as the User faces: right, up, ahead.</summary>
        private static readonly Dictionary<Hand, Vector3> HandFromHead = new Dictionary<Hand, Vector3>
        {
            [Hand.Left] = new Vector3(-0.2f, -0.35f, 0.3f),
            [Hand.Right] = new Vector3(0.2f, -0.35f, 0.3f),
        };

        /// <summary>How many frames a move may take to reach the Space's rig before the test fails.</summary>
        private const int FramesToFollow = 10;

        private readonly InputTestFixture _input = new InputTestFixture();
        private readonly Dictionary<Hand, TouchController> _controllers = new Dictionary<Hand, TouchController>();

        /// <summary>For each hand, the point its ray is aimed at; none when it's aimed at nothing.</summary>
        private readonly Dictionary<Hand, Vector3?> _aimedAt = new Dictionary<Hand, Vector3?>
        {
            [Hand.Left] = null,
            [Hand.Right] = null,
        };

        private readonly List<(Hand Hand, float Amplitude, float Duration)> _hapticImpulses =
            new List<(Hand Hand, float Amplitude, float Duration)>();

        private HapticImpulseCatcher _hapticImpulseCatcher;

        private Vector3 _head = StartingPlace + Vector3.up * EyeHeight;
        private Quaternion _headRotation = Quaternion.identity;

        /// <summary>The simulated headset, for a test that needs its controls themselves.</summary>
        public XRHMD Headset { get; private set; }

        /// <summary>
        /// The simulated controller in <paramref name="hand"/>, for a test that needs its controls themselves.
        /// </summary>
        public TouchController Controller(Hand hand) => _controllers[hand];

        /// <summary>The Input System's test fixture the rig runs in, for a test that needs it directly.</summary>
        public InputTestFixture Input => _input;

        /// <summary>
        /// Each haptic impulse sent to a controller since the rig connected, in order: the hand, its amplitude (0 to
        /// 1) and its duration in seconds, as the Space asked for it.
        /// </summary>
        public IReadOnlyList<(Hand Hand, float Amplitude, float Duration)> HapticImpulses => _hapticImpulses;

        /// <summary>
        /// Puts the Input System into its test state and adds the headset and both controllers to it, tracked, the
        /// User standing at <see cref="StartingPlace"/> facing straight ahead with both rays aimed at nothing.
        /// </summary>
        public static SimulatedRig Connect()
        {
            // A test that didn't connect the rig ends its session but leaves its Space's scene open, and its head's
            // tracked pose driver is still called after each input update. The Input System's test state would keep
            // that callback and give it back on Disconnect, by then a destroyed driver's: so the Space goes first.
            var scene = SceneManager.GetActiveScene();
            if (scene.name == SpaceLaunch.SceneName)
                foreach (var root in scene.GetRootGameObjects()) Object.DestroyImmediate(root);
            var rig = new SimulatedRig();
            rig._input.Setup();
            try
            {
                rig.StartInputClockAfterPlayModeBegan();
                RegisterLayouts();
                rig.Headset = InputSystem.AddDevice<XRHMD>();
                rig.Track(rig.Headset);
                foreach (var hand in new[] { Hand.Left, Hand.Right })
                {
                    var controller = InputSystem.AddDevice<TouchController>(hand + " Touch Controller");
                    InputSystem.SetDeviceUsage(controller,
                        hand == Hand.Left ? CommonUsages.LeftHand : CommonUsages.RightHand);
                    rig._controllers[hand] = controller;
                    rig.Track(controller);
                }

                rig.CatchHapticImpulses();

                rig.Pose();
            }
            catch
            {
                // Never leave the Input System in its test state for the tests after.
                rig._hapticImpulseCatcher?.Dispose();
                rig._input.TearDown();
                throw;
            }

            return rig;
        }

        /// <summary>
        /// Moves the test state's input clock past the moment play mode began. It starts at 0 and moves on 1/60 s a
        /// frame, but in the editor the Input System drops every event timed between leaving edit mode and entering
        /// play mode, as the editor's own input clock read those moments, about a minute in: a test that ran that many
        /// frames would lose a second of the devices' poses, and the rig would stop following them.
        /// </summary>
        private void StartInputClockAfterPlayModeBegan()
        {
            // The Input System keeps those moments to itself, and the test state its clock. The fixture's own
            // currentTime would set the clock, but stop it moving on for good.
            const BindingFlags hidden = BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
            var system = typeof(InputSystem).GetField("s_SystemObject", hidden)?.GetValue(null);
            var runtime = typeof(InputTestFixture).GetProperty("runtime", hidden)?.GetValue(_input);
            var clock = runtime?.GetType().GetProperty("currentTime");
            InvalidOperationException Moved(string what) => new InvalidOperationException(
                "the Input System no longer keeps " + what + " where the rig looks for it");
            double Moment(string name) =>
                system?.GetType().GetField(name)?.GetValue(system) is double time ? time : throw Moved(name);
            if (clock == null) throw Moved("the test state's clock");
            clock.SetValue(runtime, Math.Max(Moment("exitEditModeTime"), Moment("enterPlayModeTime")) + 1);
        }

        /// <summary>The layouts OpenXR registers when it starts, which the test state doesn't keep.</summary>
        private static void RegisterLayouts()
        {
            InputSystem.RegisterLayout<HapticControl>("Haptic");
            InputSystem.RegisterLayout<PoseControl>("Pose");
            InputSystem.RegisterLayout<TouchController>();
            // Built as declared, the thumbstick is a Vector2Control, but the controller's own setup asks for a
            // StickControl unless the project defines USE_STICK_CONTROL_THUMBSTICKS; a stick is a Vector2Control too.
            InputSystem.RegisterLayoutOverride(@"{
                ""name"": ""TouchControllerThumbstickAsStick"",
                ""extend"": """ + typeof(TouchController).Name + @""",
                ""controls"": [ { ""name"": ""thumbstick"", ""layout"": ""Stick"" } ]
            }");
        }

        /// <summary>
        /// Closes the Space, if one opened, so nothing in it still reads the simulated devices, then gives the Input
        /// System back as it was before <see cref="Connect"/>.
        /// </summary>
        /// <remarks>
        /// With no Space open, the active scene is the test runner's own, and destroying it would stop the run.
        /// </remarks>
        public IEnumerator Disconnect()
        {
            var scene = SceneManager.GetActiveScene();
            if (scene.name == SpaceLaunch.SceneName)
                foreach (var root in scene.GetRootGameObjects()) Object.Destroy(root);
            yield return null;
            _hapticImpulseCatcher?.Dispose();
            _input.TearDown();
        }

        /// <summary>Aims <paramref name="hand"/>'s ray at <paramref name="point"/>, from where it's held.</summary>
        public IEnumerator AimRay(Hand hand, Vector3 point)
        {
            _aimedAt[hand] = point;
            return Follow();
        }

        /// <summary>Aims <paramref name="hand"/>'s ray at nothing: straight up, where the Space has nothing.</summary>
        public IEnumerator AimAtNothing(Hand hand)
        {
            _aimedAt[hand] = null;
            return Follow();
        }

        /// <summary>Turns the head to look at <paramref name="point"/>, the hands turning with the body.</summary>
        public IEnumerator LookAt(Vector3 point)
        {
            _headRotation = Facing(point - _head);
            return Follow();
        }

        /// <summary>
        /// Walks to stand at <paramref name="place"/> on the floor, eyes <paramref name="eyeHeight"/> above it, still
        /// facing the same way, each ray still aimed at what it was.
        /// </summary>
        public IEnumerator WalkTo(Vector3 place, float eyeHeight = EyeHeight)
        {
            _head = place + Vector3.up * eyeHeight;
            return Follow();
        }

        /// <summary>Presses and holds a button on <paramref name="hand"/>'s controller, until it is released.</summary>
        public IEnumerator Press(Hand hand, TouchButton button) => SetButton(hand, button, true);

        /// <summary>Releases a button on <paramref name="hand"/>'s controller.</summary>
        public IEnumerator Release(Hand hand, TouchButton button) => SetButton(hand, button, false);

        private IEnumerator SetButton(Hand hand, TouchButton button, bool down)
        {
            var controller = _controllers[hand];
            var value = down ? 1f : 0f;
            switch (button)
            {
                // A full squeeze, past each analog control's press point.
                case TouchButton.Trigger:
                    _input.Set(controller.trigger, value);
                    _input.Set(controller.triggerPressed, value);
                    break;
                case TouchButton.Grip:
                    _input.Set(controller.grip, value);
                    _input.Set(controller.gripPressed, value);
                    break;
                default:
                    var right = button == TouchButton.A || button == TouchButton.B;
                    if (right != (hand == Hand.Right))
                        throw new ArgumentException(button + " isn't on the " + hand + " controller", nameof(button));
                    var primary = button == TouchButton.A || button == TouchButton.X;
                    _input.Set(primary ? controller.primaryButton : controller.secondaryButton, value);
                    break;
            }

            // The Input System takes it in at the start of the next frame, and the Space acts on it in that frame.
            yield return null;
        }

        /// <summary>Starts noting each haptic impulse sent to either controller, until the rig disconnects.</summary>
        private void CatchHapticImpulses() =>
            _hapticImpulseCatcher = new HapticImpulseCatcher((device, amplitude, duration) =>
            {
                foreach (var pair in _controllers)
                    if (pair.Value == device)
                        _hapticImpulses.Add((pair.Key, amplitude, duration));
            });

        private void Track(InputDevice device)
        {
            _input.Set((ButtonControl)device["isTracked"], 1f);
            _input.Set((IntegerControl)device["trackingState"],
                (int)(UnityEngine.XR.InputTrackingState.Position | UnityEngine.XR.InputTrackingState.Rotation));
        }

        /// <summary>
        /// A rotation looking along <paramref name="direction"/>, upright unless looking straight up or down.
        /// </summary>
        private static Quaternion Facing(Vector3 direction)
        {
            var up = Mathf.Abs(Vector3.Dot(direction.normalized, Vector3.up)) > 0.999f ? Vector3.forward : Vector3.up;
            return Quaternion.LookRotation(direction, up);
        }

        /// <summary>The way the body faces, which the hands turn with: the head direction, levelled.</summary>
        private Quaternion Body
        {
            get
            {
                var ahead = Vector3.ProjectOnPlane(_headRotation * Vector3.forward, Vector3.up);
                return ahead.sqrMagnitude < 1e-6f ? Quaternion.identity : Quaternion.LookRotation(ahead);
            }
        }

        private Vector3 HandPosition(Hand hand) => _head + Body * HandFromHead[hand];

        private Quaternion HandRotation(Hand hand)
        {
            var from = HandPosition(hand);
            return Facing(_aimedAt[hand].HasValue ? _aimedAt[hand].Value - from : Vector3.up);
        }

        /// <summary>
        /// The rig's tracking space, the XR Origin's camera offset, which the devices report their poses in; the world
        /// before the Space has opened.
        /// </summary>
        private static Transform TrackingSpace() => Camera.main == null ? null : Camera.main.transform.parent;

        /// <summary>Sends the head's and hands' poses, in the tracking space, to the simulated devices.</summary>
        private void Pose()
        {
            var space = TrackingSpace();
            Vector3 Local(Vector3 p) => space == null ? p : space.InverseTransformPoint(p);
            Quaternion LocalRotation(Quaternion r) => space == null ? r : Quaternion.Inverse(space.rotation) * r;

            _input.Set(Headset.centerEyePosition, Local(_head));
            _input.Set(Headset.centerEyeRotation, LocalRotation(_headRotation));
            _input.Set(Headset.devicePosition, Local(_head));
            _input.Set(Headset.deviceRotation, LocalRotation(_headRotation));
            foreach (var pair in _controllers)
            {
                var position = Local(HandPosition(pair.Key));
                var rotation = LocalRotation(HandRotation(pair.Key));
                _input.Set(pair.Value.pointerPosition, position);
                _input.Set(pair.Value.pointerRotation, rotation);
                _input.Set(pair.Value.devicePosition, position);
                _input.Set(pair.Value.deviceRotation, rotation);
            }
        }

        /// <summary>
        /// Sends the poses, then waits for the Space's camera and controllers to take them up; fails the test if they
        /// don't, which means the rig no longer binds to these devices.
        /// </summary>
        private IEnumerator Follow()
        {
            Pose();
            var parts = new List<(string Name, Transform Transform, Vector3 Position, Quaternion Rotation)>();
            if (Camera.main != null) parts.Add(("the head", Camera.main.transform, _head, _headRotation));
            foreach (var hand in _controllers.Keys)
            {
                var controller = GameObject.Find(hand + "Hand Controller");
                if (controller != null)
                    parts.Add((hand + " controller", controller.transform, HandPosition(hand), HandRotation(hand)));
            }

            for (var frame = 0; frame < FramesToFollow; frame++)
            {
                yield return null;
                if (!parts.TrueForAll(p => Vector3.Distance(p.Transform.position, p.Position) < 1e-4f &&
                                           Quaternion.Angle(p.Transform.rotation, p.Rotation) < 0.1f))
                    continue;
                // The rays raycast against the colliders as the last physics step left them, and none may have run
                // since the Charts moved: in the editor frames come faster than fixed steps, where on the headset a
                // step comes every frame or so. So the rig waits for one, then for the frame after, when the rays look
                // again.
                yield return new WaitForFixedUpdate();
                yield return null;
                yield break;
            }

            foreach (var p in parts)
                Assert.That((p.Transform.position, p.Transform.rotation.eulerAngles),
                    Is.EqualTo((p.Position, p.Rotation.eulerAngles)), "the Space's rig didn't follow " + p.Name);
        }
    }
}
