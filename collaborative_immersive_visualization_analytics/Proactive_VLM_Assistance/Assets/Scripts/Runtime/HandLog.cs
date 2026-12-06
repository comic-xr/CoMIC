using System;
using System.Collections.Generic;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.XR.Interaction.Toolkit;

namespace ProactiveVLM
{
    /// <summary>
    /// Logs what the User does with each hand while pointing at Charts, changing nothing they see: every Mark either
    /// ray starts or stops hovering, however briefly; every grab and release of a Chart's anchor, with the Chart's pose
    /// then; and every trigger and grip press and release.
    /// </summary>
    /// <remarks>
    /// Each ray is logged as XRI reports it. A ray hovers every Mark it passes through, not only the nearest, so one
    /// hand can hover several Marks at once; and with both rays on one Chart, DXR's single tooltip for the Chart can
    /// show a different row from the log. The screen is the truth: Dwells are built from what each Chart's tooltip
    /// showed, worked out from these hovers the way DXR shows it (<see cref="AttentionHistory"/>).
    /// </remarks>
    public sealed class HandLog : MonoBehaviour
    {
        private SessionLog _log;
        private IReadOnlyList<string> _identifierFields;
        private readonly List<Action> _unsubscribe = new List<Action>();
        private readonly List<(Hand Hand, ControllerButton Button, InputAction Action)> _buttons =
            new List<(Hand, ControllerButton, InputAction)>();

        /// <summary>Starts logging both hands to the session's <c>events.jsonl</c>, until the session's log goes.</summary>
        /// <param name="identifierFields">The Dataset's Identifier Fields, whose values each hover logs.</param>
        public static HandLog Begin(SessionLog log, IReadOnlyList<string> identifierFields, XRRayInteractor leftRay,
            XRRayInteractor rightRay)
        {
            var hands = log.gameObject.AddComponent<HandLog>();
            hands._log = log;
            hands._identifierFields = identifierFields;
            hands.Watch(Hand.Left, leftRay, "LeftHand");
            hands.Watch(Hand.Right, rightRay, "RightHand");
            return hands;
        }

        private void Watch(Hand hand, XRRayInteractor ray, string device)
        {
            void HoverStarted(HoverEnterEventArgs args)
            {
                var mark = Dxr.Charts.ReadMark(args.interactableObject);
                if (mark != null) Log((t, utc) => new MarkHoverStarted(t, utc, hand, mark, _identifierFields));
            }

            void HoverEnded(HoverExitEventArgs args)
            {
                var mark = Dxr.Charts.ReadMark(args.interactableObject);
                if (mark != null) Log((t, utc) => new MarkHoverEnded(t, utc, hand, mark, _identifierFields));
            }

            // DXR ignores the first grab after the Space opens, but the grab still happened, so it is logged.
            void Grabbed(SelectEnterEventArgs args)
            {
                var chart = Dxr.Charts.AnchoredChart(args.interactableObject);
                if (chart != null)
                    Log((t, utc) => new ChartGrabbed(t, utc, hand, chart.name, SessionLog.PoseOf(chart.transform)));
            }

            void Released(SelectExitEventArgs args)
            {
                var chart = Dxr.Charts.AnchoredChart(args.interactableObject);
                if (chart != null)
                    Log((t, utc) => new ChartReleased(t, utc, hand, chart.name, SessionLog.PoseOf(chart.transform)));
            }

            ray.hoverEntered.AddListener(HoverStarted);
            ray.hoverExited.AddListener(HoverEnded);
            ray.selectEntered.AddListener(Grabbed);
            ray.selectExited.AddListener(Released);
            _unsubscribe.Add(() =>
            {
                if (ray == null) return;
                ray.hoverEntered.RemoveListener(HoverStarted);
                ray.hoverExited.RemoveListener(HoverEnded);
                ray.selectEntered.RemoveListener(Grabbed);
                ray.selectExited.RemoveListener(Released);
            });

            // Actions of their own, beside the controller's: the grip also drives its select, which they leave be.
            foreach (var (button, control) in new[]
                     { (ControllerButton.Trigger, "{TriggerButton}"), (ControllerButton.Grip, "{GripButton}") })
            {
                var action = new InputAction(hand + " " + button, InputActionType.Button,
                    "<XRController>{" + device + "}/" + control);
                action.Enable();
                _buttons.Add((hand, button, action));
            }
        }

        private void Update()
        {
            foreach (var (hand, button, action) in _buttons)
            {
                if (action.WasPressedThisFrame()) Log((t, utc) => new ButtonPressed(t, utc, hand, button));
                if (action.WasReleasedThisFrame()) Log((t, utc) => new ButtonReleased(t, utc, hand, button));
            }
        }

        /// <summary>Logs an event made at the session's time now.</summary>
        private void Log(Func<double, DateTime, SessionEvent> at)
        {
            var (time, utc) = _log.Now();
            _log.Write(at(time, utc));
        }

        private void OnDestroy()
        {
            foreach (var unsubscribe in _unsubscribe) unsubscribe();
            foreach (var action in _buttons.Select(b => b.Action)) action.Dispose();
        }
    }
}
