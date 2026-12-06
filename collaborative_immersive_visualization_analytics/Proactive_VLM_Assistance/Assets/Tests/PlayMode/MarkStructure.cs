using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The fixed rule that decides, offline, a minimal pair member's expected structure from where the faced Chart's
    /// Marks stand in its front Chart Projection (#132): whether the Marks the User's sweep went over stand
    /// <see cref="Apart"/> from the rest, or <see cref="Among"/> them. It reads the Marks' rectangles alone, as a case
    /// saves them in <c>marks.json</c>, and is decided before any run, as a Reference Region is. The agent never sees it
    /// (ADR 0005).
    /// </summary>
    /// <remarks>
    /// A Mark's size is the median of every Mark's rectangle's width and height. The gap between two Marks is the
    /// larger of the space across and the space up or down between their rectangles, none where they overlap, so two
    /// squares side by side, or corner to corner, have almost none; and a Mark is near the swept Marks when its gap to
    /// one of them is less than <see cref="Near"/> Marks' sizes, so on the sepal heatmap a square with one empty square
    /// between it and a swept one is near, and one with two is not. The swept Marks stand apart when no other Mark is
    /// near them: at least that much empty space lies all around them. They stand among the rest when the other Marks
    /// near them stand beyond every side of the rectangle around the swept Marks, left, right, above and below, each
    /// with its middle beyond that side, so one beyond a corner counts for both sides. Otherwise neither holds, and the
    /// rule gives none.
    /// </remarks>
    public static class MarkStructure
    {
        public const string Apart = "apart";
        public const string Among = "among";

        /// <summary>How many Marks' sizes of space between two Marks, at most, leaves them near each other.</summary>
        public const float Near = 1.5f;

        /// <summary>
        /// Whether the Marks of <paramref name="swept"/>'s rows stand apart from the other <paramref name="marks"/>
        /// or among them, by the rule above; null when neither holds.
        /// </summary>
        public static string Of(IReadOnlyList<PointingMark> marks, ICollection<int> swept)
        {
            var sweptMarks = marks.Where(m => swept.Contains(m.row)).ToArray();
            if (sweptMarks.Length != swept.Count)
                throw new ArgumentException("rows swept with no Mark: " +
                                            string.Join(", ", swept.Except(marks.Select(m => m.row))));
            var size = Median(marks.SelectMany(m => new[] { m.rect[2] - m.rect[0], m.rect[3] - m.rect[1] }));
            var near = marks.Where(m => !swept.Contains(m.row) && sweptMarks.Any(s => Gap(m, s) < Near * size))
                .ToArray();
            if (near.Length == 0) return Apart;

            var left = sweptMarks.Min(m => m.rect[0]);
            var top = sweptMarks.Min(m => m.rect[1]);
            var right = sweptMarks.Max(m => m.rect[2]);
            var bottom = sweptMarks.Max(m => m.rect[3]);
            float Across(PointingMark m) => (m.rect[0] + m.rect[2]) / 2;
            float Down(PointingMark m) => (m.rect[1] + m.rect[3]) / 2;
            return near.Any(m => Across(m) < left) && near.Any(m => Across(m) > right) &&
                   near.Any(m => Down(m) < top) && near.Any(m => Down(m) > bottom)
                ? Among
                : null;
        }

        /// <summary>
        /// The larger of the space across and the space up or down between <paramref name="a"/>'s and
        /// <paramref name="b"/>'s rectangles, in pixels; none where they overlap.
        /// </summary>
        private static float Gap(PointingMark a, PointingMark b) =>
            Math.Max(Math.Max(0, Math.Max(b.rect[0] - a.rect[2], a.rect[0] - b.rect[2])),
                Math.Max(0, Math.Max(b.rect[1] - a.rect[3], a.rect[1] - b.rect[3])));

        private static float Median(IEnumerable<float> values)
        {
            var sorted = values.OrderBy(v => v).ToArray();
            return sorted.Length % 2 == 1
                ? sorted[sorted.Length / 2]
                : (sorted[sorted.Length / 2 - 1] + sorted[sorted.Length / 2]) / 2;
        }
    }
}
