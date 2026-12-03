using System;
using System.Collections.Generic;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>Which of a Chart's own axes a Chart Projection is rendered along.</summary>
    public enum ProjectionSide
    {
        /// <summary>From the side the User first faces, looking along the Chart's own z axis.</summary>
        Front,

        /// <summary>From the Chart's own right, as the User stands at its front, looking back along its x axis.</summary>
        Side,

        /// <summary>From above, looking down its y axis, with the Chart's front at the bottom of the image.</summary>
        Top,
    }

    /// <summary>
    /// A Chart Projection as the agent is given it: its Chart, by tag, its side, and its file in the session folder.
    /// </summary>
    public sealed class ChartProjection
    {
        /// <summary>The Chart's tag, such as <c>C2</c>.</summary>
        public string Chart { get; }

        public ProjectionSide Side { get; }

        /// <summary>The JPEG, relative to the session folder, such as <c>projections/C2-front.jpg</c>.</summary>
        public string File => "projections/" + Chart + "-" + NameOf(Side) + ".jpg";

        public ChartProjection(string chart, ProjectionSide side)
        {
            Chart = chart;
            Side = side;
        }

        private static readonly Dictionary<ProjectionSide, string> Names = new Dictionary<ProjectionSide, string>
        {
            [ProjectionSide.Front] = "front",
            [ProjectionSide.Side] = "side",
            [ProjectionSide.Top] = "top",
        };

        /// <summary>The name JSON gives a side.</summary>
        public static string NameOf(ProjectionSide side) => Names[side];

        /// <summary>The side JSON names <paramref name="name"/>.</summary>
        /// <exception cref="FormatException">It names none.</exception>
        internal static ProjectionSide SideNamed(string name)
        {
            foreach (var side in Names)
                if (side.Value == name)
                    return side.Key;
            throw new FormatException("\"" + name + "\" is not a side of a Chart Projection.");
        }

        internal Json ToJson() => Json.Object(
            ("chart", Json.Of(Chart)),
            ("side", Json.Of(NameOf(Side))),
            ("file", Json.Of(File)));
    }

    /// <summary>
    /// A Chart Projection was rendered, for the agent and never for the User, and is saved as a JPEG in the session
    /// folder once read back and encoded. Logged once per Chart and side, however many times the agent is given it, as
    /// a Chart's projections are kept for the session.
    /// </summary>
    public sealed class ProjectionTaken : SessionEvent
    {
        internal const string TypeName = "projection_taken";

        /// <summary>The JPEG, relative to the session folder, such as <c>projections/C2-front.jpg</c>.</summary>
        public string File { get; }

        /// <summary>The Chart's Spec file.</summary>
        public string Chart { get; }

        public ProjectionSide Side { get; }

        public override string Type => TypeName;

        public ProjectionTaken(double sessionTime, DateTime utc, string file, string chart, ProjectionSide side)
            : base(sessionTime, utc)
        {
            File = file;
            Chart = chart;
            Side = side;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("file", Json.Of(File));
            yield return ("chart", Json.Of(Chart));
            yield return ("side", Json.Of(ChartProjection.NameOf(Side)));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ProjectionTaken(sessionTime, utc, EventJson.Text(json, "file"), EventJson.Text(json, "chart"),
                ChartProjection.SideNamed(EventJson.Text(json, "side")));
    }
}
