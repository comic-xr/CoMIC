using System.Collections;
using System.IO;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A fixture whose tests each open a fixture Space on the simulated rig (<see cref="SimulatedRig"/>): it connects
    /// the rig before each test, and after it closes the Space (<see cref="TestSpace.Close"/>, which first keeps the
    /// test's session folders when <c>KEEP_TEST_SESSIONS</c> asks), disconnects the rig and deletes them, unless the
    /// fixture gives a folder it keeps (<see cref="NewKeptRecordings"/>).
    /// </summary>
    public abstract class RigFixture
    {
        /// <summary>
        /// The test's own folder for session folders: a temporary one, deleted after it, unless the fixture gives
        /// one it keeps (<see cref="NewKeptRecordings"/>).
        /// </summary>
        protected string Recordings { get; private set; }

        protected SimulatedRig Rig { get; private set; }

        /// <summary>
        /// The clock the Space opened next runs on: a <see cref="HandClock"/> for a test that moves it, or null, as
        /// each test starts, for the real one.
        /// </summary>
        protected HandClock Clock { get; set; }

        /// <summary>Whether <see cref="Recordings"/> stays after the test, as the fixture gave it.</summary>
        private bool _keepsRecordings;

        [SetUp]
        public void MakeRecordingsFolder_AndConnectTheRig()
        {
            var kept = NewKeptRecordings();
            _keepsRecordings = kept != null;
            Recordings = kept ?? NewRecordingsFolder();
            Clock = null;
            // NUnit keeps this instance between tests, so a rig that fails to connect mustn't leave the last one.
            Rig = null;
            Rig = SimulatedRig.Connect();
        }

        [UnityTearDown]
        public IEnumerator CloseTheSpace_DisconnectTheRig_AndDeleteTheRecordingsFolder()
        {
            yield return Close();
            if (Rig != null) yield return Rig.Disconnect();
            AfterTheSpaceCloses();
            if (!_keepsRecordings) Directory.Delete(Recordings, true);
        }

        /// <summary>
        /// A new, empty folder for the next test's session folders that stays after it, as a demo take's does; null,
        /// unless overridden, for a temporary one deleted after it.
        /// </summary>
        protected virtual string NewKeptRecordings() => null;

        /// <summary>Stops what the fixture started for the Space, such as a fake sidecar, once it has closed.</summary>
        protected virtual void AfterTheSpaceCloses()
        {
        }

        /// <summary>
        /// Opens the fixture Space with <paramref name="args"/>, its session folder in <see cref="Recordings"/>, on
        /// <see cref="Clock"/>.
        /// </summary>
        protected IEnumerator Open(params string[] args) => TestSpace.Open(Recordings, Clock, args);

        /// <summary>The session's folder; null before it began.</summary>
        protected string SessionFolder => TestSpace.SessionFolder(Recordings);

        /// <summary>The lines of a file in the session's folder.</summary>
        protected string[] Lines(string file) => TestSpace.Lines(Recordings, file);

        /// <summary><c>events.jsonl</c>'s events so far; none before the session began.</summary>
        protected SessionEvent[] Events() => TestSpace.Events(Recordings);

        /// <summary>
        /// Grabs <paramref name="chart"/>'s anchor with <paramref name="hand"/>'s ray and grip, aims the ray at
        /// <paramref name="point"/> and lets go, then aims the ray at nothing. A Chart follows the ray's turn and
        /// carries its anchor to where the ray points, as far away as the anchor was; but DXR ignores the first grab
        /// after the Space opens.
        /// </summary>
        protected IEnumerator Grab(Hand hand, GameObject chart, Vector3 point)
        {
            yield return Rig.AimRay(hand, MiddleOfAnchor(chart));
            yield return Rig.Press(hand, TouchButton.Grip);
            yield return Rig.AimRay(hand, point);
            // The Chart takes a few frames to settle where the ray points as it turns.
            for (var frame = 0; frame < 5; frame++) yield return null;
            yield return Rig.Release(hand, TouchButton.Grip);
            yield return Rig.AimAtNothing(hand);
        }

        /// <summary>
        /// A Dwell of a second with <paramref name="hand"/>'s ray on <paramref name="row"/>'s Mark on
        /// <paramref name="chart"/>, then the ray off onto nothing until the flicker gap has passed, so the Dwell ends:
        /// 1.5 s on <see cref="Clock"/>.
        /// </summary>
        protected IEnumerator Dwell(Hand hand, GameObject chart, int row)
        {
            yield return Rig.AimRay(hand, MarkOn(chart, row));
            yield return Clock.Pass(1);
            yield return Rig.AimAtNothing(hand);
            yield return Clock.Pass(PastTheFlickerGap);
        }

        /// <summary>Presses <paramref name="button"/> on the right controller and lets it go, moving nothing.</summary>
        protected IEnumerator PressAndRelease(TouchButton button)
        {
            yield return Rig.Press(Hand.Right, button);
            yield return Rig.Release(Hand.Right, button);
        }
    }
}
