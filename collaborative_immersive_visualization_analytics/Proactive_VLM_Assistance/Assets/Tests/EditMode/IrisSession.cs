using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>The Iris Space as the tests open it, and the events of a session in it, at times a test chose.</summary>
    internal static class IrisSession
    {
        public const string Petals = "01-petals-sepals-3d.json";
        public const string Bars = "02-sepal-width-bars.json";
        public const string Heatmap = "03-sepal-density-heatmap.json";

        public static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        /// <summary>The Analysis Goal, as in <c>DxRSpecs/Iris/_settings.json</c>.</summary>
        public const string IrisAnalysisGoal = "Look for what sets the iris species apart from one another.";

        /// <summary>The Iris Specs, as in <c>DxRSpecs/Iris</c>.</summary>
        public static readonly SpecFile[] IrisSpecs =
        {
            new SpecFile(Petals, "{\"data\":{\"url\":\"Iris.csv\",\"linked\":\"true\"},\"mark\":\"sphere\"," +
                                 "\"encoding\":{" +
                                 "\"x\":{\"field\":\"PetalLengthCm\",\"type\":\"quantitative\"}," +
                                 "\"y\":{\"field\":\"PetalWidthCm\",\"type\":\"quantitative\"}," +
                                 "\"z\":{\"field\":\"SepalLengthCm\",\"type\":\"quantitative\"}," +
                                 "\"color\":{\"field\":\"Species\",\"type\":\"nominal\"}}}"),
            new SpecFile(Bars, "{\"data\":{\"url\":\"Iris.csv\",\"linked\":\"true\"},\"mark\":\"bar\",\"width\":1200," +
                               "\"encoding\":{" +
                               "\"x\":{\"field\":\"Id\",\"type\":\"ordinal\",\"sort\":\"none\"," +
                               "\"scale\":{\"type\":\"band\",\"padding\":0.2},\"axis\":\"none\"}," +
                               "\"y\":{\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"," +
                               "\"scale\":{\"domain\":[0,4.5]}}," +
                               "\"height\":{\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"," +
                               "\"scale\":{\"domain\":[0,4.5]}}," +
                               "\"width\":{\"value\":6},\"depth\":{\"value\":6}," +
                               "\"color\":{\"field\":\"Species\",\"type\":\"nominal\"}}}"),
            new SpecFile(Heatmap, "{\"data\":{\"url\":\"Iris.csv\",\"linked\":\"true\"},\"mark\":\"rect\"," +
                                  "\"encoding\":{" +
                                  "\"x\":{\"field\":\"SepalLengthCm\",\"type\":\"ordinal\"}," +
                                  "\"y\":{\"field\":\"SepalWidthCm\",\"type\":\"ordinal\"}," +
                                  "\"width\":{\"value\":19},\"height\":{\"value\":19}," +
                                  "\"color\":{\"value\":\"#4c78a8\"},\"opacity\":{\"value\":0.3}}}"),
        };

        public static SessionEvent Opened(int petalsMarks = 150, int barsMarks = 150, int heatmapMarks = 150) =>
            new SpaceOpened(0, Start, new[]
            {
                new ChartOpened(Petals, new SpacePose(-1.5, 1, 1.25, 0, -0.38268343236509, 0, 0.923879532511287),
                    new SpaceVector(-0.1, -0.05, 0), new SpaceVector(0.6, 0.55, 0.5), petalsMarks),
                new ChartOpened(Bars, new SpacePose(0, 1.5, 2.2, 0, 0, 0, 1),
                    new SpaceVector(-0.3, -0.3, -0.01), new SpaceVector(0.3, 0.3, 0.01), barsMarks),
                new ChartOpened(Heatmap, new SpacePose(1.5, 1, 1.25, 0, 0.38268343236509, 0, 0.923879532511287),
                    new SpaceVector(-0.1, -0.05, -0.01), new SpaceVector(0.6, 0.55, 0.01), heatmapMarks),
            });

        public static Thresholds Thresholds() => new Thresholds
        {
            DwellSeconds = 0.8, FlickerGapSeconds = 0.3, ChartVisitSeconds = 1.5, PauseSeconds = 3,
        };

        /// <summary>An Iris row as the tooltip shows it: row index 41 is the flower whose Id is 42.</summary>
        public static MarkRow Mark(string chart, int rowIndex) => new MarkRow(chart, rowIndex, new[]
        {
            new KeyValuePair<string, string>("Id", (rowIndex + 1).ToString(CultureInfo.InvariantCulture)),
            new KeyValuePair<string, string>("SepalWidthCm", "3." + rowIndex % 10),
            new KeyValuePair<string, string>("Species", "Iris-setosa"),
        });

        public static SessionEvent Hover(double t, string chart, int row, Hand hand = Hand.Right) =>
            new MarkHoverStarted(t, Start.AddSeconds(t), hand, Mark(chart, row), new[] { "Id" });

        public static SessionEvent Leave(double t, string chart, int row, Hand hand = Hand.Right) =>
            new MarkHoverEnded(t, Start.AddSeconds(t), hand, Mark(chart, row), new[] { "Id" });

        /// <summary>A Dwell's hover: on at <paramref name="t"/>, off a second later.</summary>
        public static SessionEvent[] Read(double t, string chart, int row) =>
            new[] { Hover(t, chart, row), Leave(t + 1, chart, row) };

        public static SessionEvent Faced(double t, string chart) => new ChartFaced(t, Start.AddSeconds(t), chart);

        public static SessionEvent InView(double t, params string[] charts) =>
            new ChartsInView(t, Start.AddSeconds(t), charts);

        /// <summary>The request's JSON, read back, so a test can pick out one part of it.</summary>
        public static Json Read(MomentRequest request)
        {
            if (!Json.TryParse(request.ToJson(), out var json, out var error)) throw new FormatException(error);
            return json;
        }

        /// <summary>One part of a request's JSON, by its path of keys, written on one line.</summary>
        public static string Part(MomentRequest request, params string[] path) =>
            path.Aggregate(Read(request), (json, key) => json.Member(key)).Write();
    }
}
