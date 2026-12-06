using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the User does with their hands while pointing at Charts, as lines of <c>events.jsonl</c>: Mark hovers,
    /// Chart grabs and releases, and trigger and grip presses; each read back to the same event.
    /// </summary>
    public class HandEventsTests
    {
        private static readonly DateTime At = new DateTime(2026, 10, 23, 20, 47, 0, DateTimeKind.Utc).AddTicks(5000);

        private static KeyValuePair<string, string> Field(string name, string value) =>
            new KeyValuePair<string, string>(name, value);

        /// <summary>Iris's row 41 as DXR's tooltip shows it: every field, in the CSV's order.</summary>
        private static readonly MarkRow Row41 = new MarkRow("02-sepal-width-bars.json", 41, new[]
        {
            Field("Id", "42"), Field("SepalLengthCm", "4.5"), Field("SepalWidthCm", "2.3"),
            Field("PetalLengthCm", "1.3"), Field("PetalWidthCm", "0.3"), Field("Species", "Iris-setosa"),
        });

        private static readonly string[] IrisIdentifiers = { "Id" };

        [Test]
        public void HoverStart_IsOneLine_WithHandChartRowIndexIdentifierValues_AndTheRowAsTheTooltipShowsIt()
        {
            var started = new MarkHoverStarted(61.5, At, Hand.Right, Row41, IrisIdentifiers);

            Assert.That(started.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"mark_hover_started\",\"session_time\":61.5,\"utc\":\"2026-10-23T20:47:00.000500Z\"," +
                "\"hand\":\"right\",\"chart\":\"02-sepal-width-bars.json\",\"row_index\":41," +
                "\"identifiers\":{\"Id\":\"42\"}," +
                "\"row\":{\"Id\":\"42\",\"SepalLengthCm\":\"4.5\",\"SepalWidthCm\":\"2.3\",\"PetalLengthCm\":\"1.3\"," +
                "\"PetalWidthCm\":\"0.3\",\"Species\":\"Iris-setosa\"}}"));
        }

        [Test]
        public void HoverStart_ReadsBackAsTheSameEvent()
        {
            var read = (MarkHoverStarted)SessionEvent.Parse(
                new MarkHoverStarted(61.5, At, Hand.Right, Row41, IrisIdentifiers).ToJsonLine());

            Assert.That(read.SessionTime, Is.EqualTo(61.5));
            Assert.That(read.Utc, Is.EqualTo(At));
            Assert.That(read.Hand, Is.EqualTo(Hand.Right));
            Assert.That(read.Chart, Is.EqualTo("02-sepal-width-bars.json"));
            Assert.That(read.RowIndex, Is.EqualTo(41));
            Assert.That(read.Identifiers, Is.EqualTo(new[] { Field("Id", "42") }));
            Assert.That(read.Row, Is.EqualTo(Row41.Row));
        }

        [Test]
        public void HoverEnd_IsOneLine_WithHandChartRowIndexAndIdentifierValues_ButNotTheRow()
        {
            var ended = new MarkHoverEnded(62.25, At, Hand.Left, Row41, IrisIdentifiers);

            Assert.That(ended.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"mark_hover_ended\",\"session_time\":62.25,\"utc\":\"2026-10-23T20:47:00.000500Z\"," +
                "\"hand\":\"left\",\"chart\":\"02-sepal-width-bars.json\",\"row_index\":41," +
                "\"identifiers\":{\"Id\":\"42\"}}"));
        }

        [Test]
        public void Hover_OnADatasetWithNoIdentifierFields_HasNoIdentifierValues_AndReadsBack()
        {
            var ended = new MarkHoverEnded(62.25, At, Hand.Left, Row41, new string[0]);
            var line = ended.ToJsonLine();
            var read = (MarkHoverEnded)SessionEvent.Parse(line);

            Assert.That(line, Does.EndWith("\"row_index\":41,\"identifiers\":{}}"));
            Assert.That(read.Hand, Is.EqualTo(Hand.Left));
            Assert.That(read.Chart, Is.EqualTo("02-sepal-width-bars.json"));
            Assert.That(read.RowIndex, Is.EqualTo(41));
            Assert.That(read.Identifiers, Is.Empty);
            Assert.That(read.ToJsonLine(), Is.EqualTo(line));
        }

        [Test]
        public void Grab_IsOneLine_WithHandChart_AndTheChartsPoseAtThatMoment()
        {
            var grabbed = new ChartGrabbed(70, At, Hand.Right, "03-sepal-scatter.json",
                new SpacePose(1.5, 1, 1.25, 0, 0.38268343236509, 0, 0.923879532511287));

            Assert.That(grabbed.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"chart_grabbed\",\"session_time\":70,\"utc\":\"2026-10-23T20:47:00.000500Z\"," +
                "\"hand\":\"right\",\"chart\":\"03-sepal-scatter.json\",\"position\":[1.5,1,1.25]," +
                "\"rotation\":[0,0.38268343236509,0,0.923879532511287]}"));
        }

        [Test]
        public void Release_ReadsBackAsTheSameEvent()
        {
            var released = new ChartReleased(74.125, At, Hand.Left, "03-sepal-scatter.json",
                new SpacePose(1.2, 1.1, 1.5, 0.1, 0.2, 0.3, 0.927361849549570));
            var line = released.ToJsonLine();
            var read = (ChartReleased)SessionEvent.Parse(line);

            Assert.That(line, Does.StartWith("{\"type\":\"chart_released\","));
            Assert.That(read.SessionTime, Is.EqualTo(74.125));
            Assert.That(read.Hand, Is.EqualTo(Hand.Left));
            Assert.That(read.Chart, Is.EqualTo("03-sepal-scatter.json"));
            var pose = read.Pose;
            Assert.That(new[] { pose.X, pose.Y, pose.Z, pose.Qx, pose.Qy, pose.Qz, pose.Qw },
                Is.EqualTo(new[] { 1.2, 1.1, 1.5, 0.1, 0.2, 0.3, 0.927361849549570 }));
        }

        [Test]
        public void ButtonPress_IsOneLine_WithHandAndButton()
        {
            Assert.That(new ButtonPressed(80, At, Hand.Left, ControllerButton.Trigger).ToJsonLine(), Is.EqualTo(
                "{\"type\":\"button_pressed\",\"session_time\":80,\"utc\":\"2026-10-23T20:47:00.000500Z\"," +
                "\"hand\":\"left\",\"button\":\"trigger\"}"));
        }

        [Test]
        public void ButtonPressesAndReleases_OnEachHand_ReadBackAsTheSameEvents()
        {
            var events = new SessionEvent[]
            {
                new ButtonPressed(80, At, Hand.Right, ControllerButton.Grip),
                new ButtonReleased(80.5, At, Hand.Right, ControllerButton.Grip),
                new ButtonPressed(81, At, Hand.Left, ControllerButton.Trigger),
                new ButtonReleased(81.5, At, Hand.Left, ControllerButton.Trigger),
            };

            var read = events.Select(e => SessionEvent.Parse(e.ToJsonLine())).ToList();

            Assert.That(read.Select(e => e.GetType()),
                Is.EqualTo(new[] { typeof(ButtonPressed), typeof(ButtonReleased), typeof(ButtonPressed), typeof(ButtonReleased) }));
            Assert.That(read.Cast<ButtonEvent>().Select(e => (e.SessionTime, e.Hand, e.Button)), Is.EqualTo(new[]
            {
                (80, Hand.Right, ControllerButton.Grip), (80.5, Hand.Right, ControllerButton.Grip),
                (81, Hand.Left, ControllerButton.Trigger), (81.5, Hand.Left, ControllerButton.Trigger),
            }));
        }

        [Test]
        public void UnknownHand_IsAFormatError_NamingTheField()
        {
            var error = Assert.Throws<FormatException>(() => SessionEvent.Parse(
                "{\"type\":\"button_pressed\",\"session_time\":1,\"utc\":\"2026-10-23T20:46:05.000000Z\"," +
                "\"hand\":\"middle\",\"button\":\"grip\"}"));

            Assert.That(error.Message, Is.EqualTo("\"hand\" must be \"left\" or \"right\"."));
        }
    }
}
