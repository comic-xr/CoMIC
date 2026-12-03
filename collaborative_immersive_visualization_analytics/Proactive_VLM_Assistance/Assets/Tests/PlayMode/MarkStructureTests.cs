using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The fixed rule that decides a minimal pair member's expected structure (#132), on Marks laid out as the sepal
    /// heatmap's: 19-pixel squares, one every 20 pixels across and down.
    /// </summary>
    public class MarkStructureTests
    {
        /// <summary>
        /// A square at <paramref name="column"/> and <paramref name="line"/> of the grid, drawing row
        /// <paramref name="row"/>.
        /// </summary>
        private static PointingMark Square(int row, int column, int line) => new PointingMark
        {
            row = row,
            rect = new float[] { column * 20, line * 20, column * 20 + 19, line * 20 + 19 },
        };

        /// <summary>The squares at <paramref name="places"/>, each drawing the row of its place in the list.</summary>
        private static List<PointingMark> Squares(params (int Column, int Line)[] places) =>
            places.Select((place, row) => Square(row, place.Column, place.Line)).ToList();

        [Test]
        public void SweptMarksWithOtherMarksSideBySideOnEverySide_StandAmongThem()
        {
            // Rows 0 and 1 swept, at (5, 5) and (6, 5); the rest beside them, left, right, above and below.
            var marks = Squares((5, 5), (6, 5), (4, 5), (7, 5), (5, 4), (6, 6), (12, 12));

            Assert.That(MarkStructure.Of(marks, new[] { 0, 1 }), Is.EqualTo(MarkStructure.Among));
        }

        [Test]
        public void OtherMarksCornerToCornerWithTheSweptOnes_CountForBothSidesTheyStandBeyond()
        {
            var marks = Squares((5, 5), (4, 4), (6, 6));

            Assert.That(MarkStructure.Of(marks, new[] { 0 }), Is.EqualTo(MarkStructure.Among),
                "above and left, then below and right");
        }

        [Test]
        public void OtherMarksOneEmptySquareAwayOnEverySide_StillStandAroundTheSweptOnes()
        {
            var marks = Squares((5, 5), (3, 5), (7, 5), (5, 3), (5, 7));

            Assert.That(MarkStructure.Of(marks, new[] { 0 }), Is.EqualTo(MarkStructure.Among));
        }

        [Test]
        public void SweptMarksWithTwoEmptySquaresAllAroundThem_StandApartFromTheRest()
        {
            // Three squares away: two squares' width, and a pixel, of empty space between.
            var marks = Squares((5, 5), (5, 6), (2, 5), (8, 6), (5, 2), (5, 9), (2, 2));

            Assert.That(MarkStructure.Of(marks, new[] { 0, 1 }), Is.EqualTo(MarkStructure.Apart));
        }

        [Test]
        public void OtherMarksNearTheSweptOnesOnSomeSidesOnly_GiveNoStructure()
        {
            var marks = Squares((5, 5), (6, 5), (5, 4), (4, 4));

            Assert.That(MarkStructure.Of(marks, new[] { 0 }), Is.Null, "none below the swept Mark");
        }
    }
}
