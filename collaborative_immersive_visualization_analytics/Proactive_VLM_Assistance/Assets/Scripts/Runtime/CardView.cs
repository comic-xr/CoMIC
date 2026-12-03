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
    /// Shows the User each Offer Card the sidecar answers with that <see cref="CardLifecycle"/> lets through: text on a
    /// pale panel just above the faced Chart's top edge, turned to the User, with a short pulse on the hand that last
    /// pointed. B on the right controller dismisses it; left unanswered, it fades. Every Card shown, suppressed,
    /// dismissed, ignored or faded is logged to <c>events.jsonl</c>. A, accepting the offer, is
    /// <see cref="AgentSteps"/>', which shows the agent's steps on the Card (<see cref="Rewrite"/>).
    /// </summary>
    public sealed class CardView : MonoBehaviour
    {
        /// <summary>The height of a line of a Card's text, in metres: readable from the middle of the arc.</summary>
        private const float LineHeight = 0.045f;

        /// <summary>The most characters on a line of a Card's text.</summary>
        private const int Columns = 40;

        /// <summary>The space between the top of everything the Chart draws and the bottom of the Card's panel.</summary>
        private const float Gap = 0.08f;

        /// <summary>The panel's margin around the text.</summary>
        private const float Padding = 0.03f;

        /// <summary>The pulse when a Card shows: half strength, short enough to notice without startling.</summary>
        private const float PulseAmplitude = 0.5f;
        private const float PulseSeconds = 0.15f;

        /// <summary>
        /// An underline's thickness, and how far below the baseline its middle is, as shares of the font's size: as
        /// Arial underlines.
        /// </summary>
        private const float UnderlineThickness = 0.07f;
        private const float UnderlineBelow = 0.1f;

        private SessionLog _log;
        private Transform _head;
        private Dictionary<string, GameObject> _charts;

        /// <summary>The box around everything each Chart draws, in its own frame, by Spec file.</summary>
        private Dictionary<string, (Vector3 Min, Vector3 Max)> _boxes;

        private XRRayInteractor _leftRay;
        private XRRayInteractor _rightRay;
        private InputAction _dismiss;
        private SidecarLink _link;

        private GameObject _card;
        private TextMesh _text;
        private Material _panel;

        /// <summary>What the underlines of the Card showing are drawn with; null when it underlines nothing.</summary>
        private Material _underline;

        /// <summary>The Card showing now, as logged; null when none is.</summary>
        public CardShown Showing => _card != null ? _log.Cards.Showing : null;

        /// <summary>
        /// Where the Card showing stands in the Space, turned to the User: the bottom middle of its text, a padding
        /// (3 cm) above its panel's bottom edge; null when none is showing.
        /// </summary>
        public Transform Placement => _card != null ? _card.transform : null;

        /// <summary>A Card was shown and logged: the Card, with its cited IDs, and where it stands.</summary>
        public event Action<CardShown, Transform> Shown;

        /// <summary>
        /// The Card showing went and was logged: dismissed with B, or ignored, or, after A, faded.
        /// </summary>
        public event Action<CardGone> Gone;

        /// <summary>
        /// Shows the Cards the sidecar answers with through <paramref name="link"/>, above the Charts of
        /// <paramref name="space"/>, turned to <paramref name="head"/>, pulsing <paramref name="leftRay"/> or
        /// <paramref name="rightRay"/>; <paramref name="dismissCard"/>, B, dismisses them, and is disposed with this.
        /// </summary>
        public static CardView Begin(SessionLog log, SidecarLink link, OpenedSpace space, Transform head,
            XRRayInteractor leftRay, XRRayInteractor rightRay, InputAction dismissCard)
        {
            var view = new GameObject("Card View").AddComponent<CardView>();
            view._log = log;
            view._link = link;
            view._head = head;
            view._charts = space.Charts.ToDictionary(c => c.name);
            // Measured once, as the Space opens: a Chart's drawing doesn't change as it moves, and a Finding standing
            // on it isn't part of it.
            view._boxes = space.Charts.ToDictionary(c => c.name, HeadTracker.Box);
            view._leftRay = leftRay;
            view._rightRay = rightRay;
            view._dismiss = dismissCard;
            dismissCard.Enable();
            link.Answered += view.Answered;
            return view;
        }

        /// <summary>Shows the sidecar's Card, or logs why not.</summary>
        private void Answered(HelpNeededMoment moment, AgentResponse response)
        {
            if (_log == null) return;
            var (time, utc) = _log.Now();
            var answered = _log.Cards.Answered(moment, response, time, utc);
            _log.Write(answered);
            if (!(answered is CardShown shown)) return;

            Build(shown);
            (shown.Hand == Hand.Left ? _leftRay : _rightRay).SendHapticImpulse(PulseAmplitude, PulseSeconds);
            Shown?.Invoke(shown, _card.transform);
        }

        /// <summary>The Card's text on its panel, standing on the Chart's top edge, turned to the User.</summary>
        private void Build(CardShown shown)
        {
            var chart = _charts[shown.Chart];
            _card = new GameObject("Card " + shown.Moment);
            // Built unturned, so the text's bounds in the Space are its own size.
            _card.transform.position = Above(chart, _boxes[shown.Chart]) + Vector3.up * (Gap + Padding);
            Fill(CardMarkup.Lines(shown.Card.Text, Columns));
            TurnToHead();
        }

        /// <summary>
        /// Shows <paramref name="paragraphs"/> on the Card showing in place of what it showed, each broken into lines
        /// of its own, the panel growing upward from where it stands, as the agent's steps on an accepted offer are
        /// shown, a line each; nothing when no Card is showing.
        /// </summary>
        public void Rewrite(IEnumerable<string> paragraphs)
        {
            if (_card == null) return;
            var rotation = _card.transform.rotation;
            _card.transform.rotation = Quaternion.identity;
            foreach (Transform child in _card.transform)
            {
                // Gone at once, though destroyed at the frame's end.
                child.gameObject.SetActive(false);
                Destroy(child.gameObject);
            }
            Destroy(_panel);
            if (_underline != null) Destroy(_underline);
            _underline = null;
            Fill(paragraphs.SelectMany(p => CardMarkup.Lines(p, Columns)).ToList());
            _card.transform.rotation = rotation;
        }

        /// <summary>The Card's text and its panel, on the Card standing unturned.</summary>
        private void Fill(IReadOnlyList<CardMarkup.Line> lines)
        {
            _text = SpaceText.Create("Card Text", _card.transform, LineHeight);
            _text.text = string.Join("\n", lines.Select(l => l.Text));
            var textBounds = _text.GetComponent<Renderer>().bounds;

            var panel = GameObject.CreatePrimitive(PrimitiveType.Quad);
            panel.name = "Card Panel";
            // The panel isn't something the rays point at.
            Destroy(panel.GetComponent<Collider>());
            panel.transform.SetParent(_card.transform, false);
            // Just behind the text, as the User sees it.
            panel.transform.localPosition = textBounds.center - _card.transform.position + new Vector3(0, 0, 0.005f);
            panel.transform.localScale = new Vector3(textBounds.size.x + 2 * Padding, textBounds.size.y + 2 * Padding, 1);
            // Sprites/Default is always in builds, and fades by its colour's alpha.
            _panel = new Material(Shader.Find("Sprites/Default")) { color = SpaceColors.CardBackground };
            panel.GetComponent<Renderer>().sharedMaterial = _panel;
            Underline(lines, textBounds);
        }

        /// <summary>
        /// Draws a line under each underlined stretch of the Card's text, as a TextMesh has no underline: just below the
        /// baseline of its line, from its first letter to its last. A TextMesh centres each line, and places each
        /// character by its advance, with no kerning, a <see cref="TextMesh.characterSize"/> tenth of a metre a pixel.
        /// </summary>
        private void Underline(IReadOnlyList<CardMarkup.Line> lines, Bounds textBounds)
        {
            if (lines.All(l => l.Underlined.Count == 0)) return;
            var font = _text.font;
            var metres = _text.characterSize / 10f;
            font.RequestCharactersInTexture(string.Join("", lines.Select(l => l.Text)) + "g", _text.fontSize,
                _text.fontStyle);
            float Advance(char c) =>
                font.GetCharacterInfo(c, out var info, _text.fontSize, _text.fontStyle) ? info.advance * metres : 0;
            font.GetCharacterInfo('g', out var g, _text.fontSize, _text.fontStyle);
            // From the bottom of a line's box to its baseline: as deep as a descender goes.
            var descent = -g.minY * metres;
            var pitch = LinePitch();
            var thickness = _text.fontSize * metres * UnderlineThickness;
            var below = _text.fontSize * metres * UnderlineBelow;

            // Drawn after the panel, whichever is nearer the User: both are transparent, which sorts by distance.
            _underline = new Material(Shader.Find("Sprites/Default")) { color = SpaceColors.Text };
            _underline.renderQueue = _panel.renderQueue + 1;
            // Built unturned, so the Card's own frame is the Space's, moved to the Card.
            var origin = textBounds.center - _card.transform.position;
            var bottom = textBounds.min.y - _card.transform.position.y;
            for (var i = 0; i < lines.Count; i++)
            {
                var text = lines[i].Text;
                var left = origin.x - text.Sum(Advance) / 2;
                var baseline = bottom + (lines.Count - 1 - i) * pitch + descent;
                foreach (var (start, length) in lines[i].Underlined)
                {
                    var from = left + text.Take(start).Sum(Advance);
                    var width = text.Skip(start).Take(length).Sum(Advance);
                    var line = GameObject.CreatePrimitive(PrimitiveType.Quad);
                    line.name = "Card Underline";
                    Destroy(line.GetComponent<Collider>());
                    line.transform.SetParent(_card.transform, false);
                    line.transform.localPosition = new Vector3(from + width / 2, baseline - below, origin.z);
                    line.transform.localScale = new Vector3(width, thickness, 1);
                    line.GetComponent<Renderer>().sharedMaterial = _underline;
                }
            }
        }

        /// <summary>From one line of a Card's text to the next, as its TextMesh spaces them.</summary>
        private float LinePitch()
        {
            var text = _text.text;
            _text.text = "g";
            var one = _text.GetComponent<Renderer>().bounds.size.y;
            _text.text = "g\ng";
            var two = _text.GetComponent<Renderer>().bounds.size.y;
            _text.text = text;
            return two - one;
        }

        /// <summary>The middle of the top of everything a Chart draws, <paramref name="box"/>, where it stands now.</summary>
        private static Vector3 Above(GameObject chart, (Vector3 Min, Vector3 Max) box)
        {
            var (min, max) = box;
            var t = chart.transform;
            var top = new[] { min.x, max.x }.SelectMany(x => new[] { min.z, max.z }.SelectMany(z =>
                    new[] { min.y, max.y }.Select(y => (t.position + t.rotation * new Vector3(x, y, z)).y)))
                .Max();
            var middle = t.position + t.rotation * ((min + max) / 2);
            return new Vector3(middle.x, top, middle.z);
        }

        private void Update()
        {
            if (_log == null || _card == null) return;
            var (time, utc) = _log.Now();
            CardGone gone = _dismiss.WasPressedThisFrame() ? _log.Cards.Dismiss(time, utc) : null;
            gone = gone ?? _log.Cards.Advance(time, utc);
            if (gone == null)
            {
                Fade((float)_log.Cards.Opacity(time));
                return;
            }

            _log.Write(gone);
            Destroy(_card);
            _card = null;
            Destroy(_panel);
            if (_underline != null) Destroy(_underline);
            _underline = null;
            Gone?.Invoke(gone);
        }

        private void Fade(float opacity)
        {
            var text = _text.color;
            _text.color = new Color(text.r, text.g, text.b, opacity);
            var panel = _panel.color;
            _panel.color = new Color(panel.r, panel.g, panel.b, opacity);
            if (_underline == null) return;
            var underline = _underline.color;
            _underline.color = new Color(underline.r, underline.g, underline.b, opacity);
        }

        // After the head moves, in Update.
        private void LateUpdate()
        {
            if (_card != null) TurnToHead();
        }

        /// <summary>Turns the Card about the vertical to face the User, so it stays upright.</summary>
        private void TurnToHead()
        {
            var away = _card.transform.position - _head.position;
            away.y = 0;
            if (away.sqrMagnitude > 1e-6f) _card.transform.rotation = Quaternion.LookRotation(away);
        }

        private void OnDestroy()
        {
            if (_link != null) _link.Answered -= Answered;
            _dismiss?.Dispose();
            if (_panel != null) Destroy(_panel);
            if (_underline != null) Destroy(_underline);
        }
    }
}
