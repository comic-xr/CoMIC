using System.Collections.Generic;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// Shows each Finding the agent ends a run with as an annotation on its Chart, for the rest of the session: its title
    /// and label on a pale blue note below the Chart's front, turned to the User, with a leader line up to the middle of
    /// the Chart's bottom front edge. The note is parented to the Chart, so it moves and turns with it. A second
    /// Finding on the same Chart hangs below the first.
    /// </summary>
    public sealed class FindingView : MonoBehaviour
    {
        /// <summary>The height of a line of a Finding's title, in metres, as a Card's.</summary>
        private const float TitleHeight = 0.045f;

        /// <summary>The height of a line of its label, a little smaller.</summary>
        private const float LabelHeight = 0.035f;

        /// <summary>The most characters on a line of the title, as on a Card, and of the label.</summary>
        private const int TitleColumns = 40;
        private const int LabelColumns = 48;

        /// <summary>The space between the bottom of everything the Chart draws and the top of the first note.</summary>
        private const float Gap = 0.08f;

        /// <summary>The space between one note and the next below it.</summary>
        private const float Spacing = 0.03f;

        /// <summary>The note's margin around its text, and between the title and the label.</summary>
        private const float Padding = 0.03f;

        private const float LeaderWidth = 0.003f;

        /// <summary>One annotation: its note, its leader line, and the point on its Chart the line goes to.</summary>
        private sealed class Annotation
        {
            public Transform Chart;
            public Transform Note;
            public LineRenderer Leader;

            /// <summary>Where the leader line meets the Chart, in the Chart's own frame.</summary>
            public Vector3 Anchor;

            /// <summary>The middle of the note's top edge, in the note's own frame.</summary>
            public Vector3 Top;
        }

        private Transform _head;
        private Dictionary<string, GameObject> _charts;
        private Dictionary<string, (Vector3 Min, Vector3 Max)> _boxes;
        private readonly List<Annotation> _annotations = new List<Annotation>();

        /// <summary>How far below each Chart's box the next note's top goes, by Spec file.</summary>
        private readonly Dictionary<string, float> _below = new Dictionary<string, float>();

        private Material _panel;
        private Material _leader;

        /// <summary>Shows the Findings on the Charts of <paramref name="space"/>, turned to <paramref name="head"/>.</summary>
        public static FindingView Begin(OpenedSpace space, Transform head)
        {
            var view = new GameObject("Finding View").AddComponent<FindingView>();
            view._head = head;
            view._charts = space.Charts.ToDictionary(c => c.name);
            // Measured once, as the Space opens, as a note parented to a Chart isn't part of what it draws.
            view._boxes = space.Charts.ToDictionary(c => c.name, HeadTracker.Box);
            // Sprites/Default is always in builds.
            view._panel = new Material(Shader.Find("Sprites/Default")) { color = SpaceColors.FindingBackground };
            view._leader = new Material(Shader.Find("Sprites/Default"));
            return view;
        }

        /// <summary>Shows <paramref name="finding"/> on its Chart, where it stays for the session.</summary>
        /// <returns>The annotation, named <c>Finding</c> and its step's ID, a child of the Chart.</returns>
        public GameObject Show(FindingShown finding)
        {
            var chart = _charts[finding.Chart];
            var (min, max) = _boxes[finding.Chart];
            var root = new GameObject("Finding " + finding.Step);
            // Built unturned at the Space's origin, so the text's bounds are its own size.
            var note = new GameObject("Finding Note").transform;
            note.SetParent(root.transform, false);

            var label = SpaceText.Create("Finding Label", note, LabelHeight);
            label.text = SpaceText.Wrap(finding.Label, LabelColumns);
            var labelBounds = label.GetComponent<Renderer>().bounds;
            var title = SpaceText.Create("Finding Title", note, TitleHeight);
            title.fontStyle = FontStyle.Bold;
            title.text = SpaceText.Wrap(finding.Title, TitleColumns);
            title.transform.localPosition = new Vector3(0, labelBounds.max.y + Padding, 0);
            var titleBounds = title.GetComponent<Renderer>().bounds;

            var left = Mathf.Min(labelBounds.min.x, titleBounds.min.x) - Padding;
            var right = Mathf.Max(labelBounds.max.x, titleBounds.max.x) + Padding;
            var bottom = labelBounds.min.y - Padding;
            var top = titleBounds.max.y + Padding;
            var panel = GameObject.CreatePrimitive(PrimitiveType.Quad);
            panel.name = "Finding Panel";
            // The note isn't something the rays point at.
            Destroy(panel.GetComponent<Collider>());
            panel.transform.SetParent(note, false);
            // Just behind the text, as the User sees it.
            panel.transform.localPosition = new Vector3((left + right) / 2, (bottom + top) / 2, 0.005f);
            panel.transform.localScale = new Vector3(right - left, top - bottom, 1);
            panel.GetComponent<Renderer>().sharedMaterial = _panel;
            // Drawn before the text, whichever is nearer the User: all three are transparent, which sorts by distance,
            // and the User, looking down at the note, is nearer its middle than the label below it.
            _panel.renderQueue = label.GetComponent<Renderer>().sharedMaterial.renderQueue - 1;

            // Below the middle of the Chart's front, the first note a gap under its bottom, each next one under the last.
            var anchor = new Vector3((min.x + max.x) / 2, min.y, min.z);
            _below.TryGetValue(finding.Chart, out var below);
            var t = chart.transform;
            root.transform.position = t.position + t.rotation * anchor + Vector3.down * (Gap + below + top);
            root.transform.SetParent(t, true);
            _below[finding.Chart] = below + (top - bottom) + Spacing;

            var leader = new GameObject("Finding Leader").AddComponent<LineRenderer>();
            leader.transform.SetParent(root.transform, false);
            leader.useWorldSpace = true;
            leader.widthMultiplier = LeaderWidth;
            leader.positionCount = 2;
            leader.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            leader.receiveShadows = false;
            leader.sharedMaterial = _leader;
            leader.startColor = leader.endColor = SpaceColors.FindingLeader;

            var annotation = new Annotation
            {
                Chart = t, Note = note, Leader = leader, Anchor = anchor, Top = new Vector3(0, top, 0),
            };
            _annotations.Add(annotation);
            Place(annotation);
            return root;
        }

        // After the head moves, and after anything moved a Chart, in Update.
        private void LateUpdate()
        {
            _annotations.RemoveAll(a => a.Note == null);
            foreach (var annotation in _annotations) Place(annotation);
        }

        /// <summary>Turns the note about the vertical to face the User, and draws its leader line up to the Chart.</summary>
        private void Place(Annotation annotation)
        {
            var away = annotation.Note.position - _head.position;
            away.y = 0;
            if (away.sqrMagnitude > 1e-6f) annotation.Note.rotation = Quaternion.LookRotation(away);
            var chart = annotation.Chart;
            annotation.Leader.SetPosition(0, annotation.Note.TransformPoint(annotation.Top));
            annotation.Leader.SetPosition(1, chart.position + chart.rotation * annotation.Anchor);
        }

        private void OnDestroy()
        {
            if (_panel != null) Destroy(_panel);
            if (_leader != null) Destroy(_leader);
        }
    }
}
