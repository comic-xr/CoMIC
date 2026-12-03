using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>Reading a Dataset's CSV text into records, each with the line it starts on.</summary>
    public class CsvTests
    {
        private static List<CsvRecord> Read(string csv)
        {
            Assert.That(Csv.TryRead(csv, out var records, out var error), Is.True, error);
            Assert.That(error, Is.Null);
            return records;
        }

        private static (int, string)[] LinesAndFields(IEnumerable<CsvRecord> records) =>
            records.Select(r => (r.Line, string.Join("|", r.Fields))).ToArray();

        [Test]
        public void HeaderAndRows_AreRecordsNumberedFromLineOne()
        {
            var records = Read(
                "Region,Sales\n" +
                "West,100\n" +
                "East,50\n");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Region|Sales"), (2, "West|100"), (3, "East|50"),
            }));
        }

        [Test]
        public void EmptyFields_AreKeptAsEmptyStrings()
        {
            var records = Read("Region,Sales,Note\nWest,,late\n,40,\n");

            Assert.That(records[1].Fields, Is.EqualTo(new[] { "West", "", "late" }));
            Assert.That(records[2].Fields, Is.EqualTo(new[] { "", "40", "" }));
        }

        [Test]
        public void QuotedFields_HoldCommasAndDoubledQuotes_WithWindowsLineEndings()
        {
            var records = Read(
                "\"Store, City\",Sales\r\n" +
                "\"Main St, Fairfax\",10\r\n" +
                "\"The \"\"Annex\"\"\",\"5\"\r\n");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Store, City|Sales"), (2, "Main St, Fairfax|10"), (3, "The \"Annex\"|5"),
            }));
        }

        [Test]
        public void QuotedLineBreak_StaysInTheField_AndLaterRecordsKeepTheirLines()
        {
            var records = Read("Region,Sales\n\"West\r\nCoast\",1\nEast,2\n");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Region|Sales"), (2, "West\nCoast|1"), (4, "East|2"),
            }));
        }

        [Test]
        public void OldMacLineEndings_SeparateRecords()
        {
            var records = Read("Region,Sales\rWest,1\rEast,2,3\r");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Region|Sales"), (2, "West|1"), (3, "East|2|3"),
            }));
        }

        [Test]
        public void ByteOrderMark_IsIgnored_AndOnlyUnquotedFieldsAreTrimmed()
        {
            var records = Read("﻿Region,Sales\n West , 2 \n\" East\",4\n");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Region|Sales"), (2, "West|2"), (3, " East|4"),
            }));
        }

        [Test]
        public void EmptyLines_AreSkipped_WithoutShiftingLaterLines()
        {
            var records = Read("Region,Sales\n\r\n\nWest,1\n\n");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[] { (1, "Region|Sales"), (4, "West|1") }));
        }

        [Test]
        public void LineOfOnlySpaces_IsARecordOfOneEmptyField()
        {
            // As DXR reads it: a row with no values.
            var records = Read("Region,Sales\n \t\r\nWest,1\n  ");

            Assert.That(LinesAndFields(records), Is.EqualTo(new[]
            {
                (1, "Region|Sales"), (2, ""), (3, "West|1"), (4, ""),
            }));
        }

        [TestCase("")]
        [TestCase("\r\n\n")]
        public void EmptyText_HasNoRecords(string csv)
        {
            Assert.That(Read(csv), Is.Empty);
        }

        [Test]
        public void UnclosedQuote_IsAnErrorNamingTheLineItOpenedOn()
        {
            var read = Csv.TryRead("Region,Sales\nWest,\"100\nEast,50\n", out _, out var error);

            Assert.That(read, Is.False);
            Assert.That(error, Is.EqualTo("the quote opened on line 2 is never closed."));
        }
    }
}
