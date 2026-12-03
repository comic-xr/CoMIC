using System.Globalization;
using System.Threading;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Opening a Space checks every Spec against the folder's Dataset before anything is drawn, and stops at the first
    /// failure with one error naming the Spec.
    /// </summary>
    [SetCulture("en-US")]
    public class CheckSpecsTests
    {
        private const string Cars =
            "Name,Origin,Horsepower,Weight\n" +
            "chevelle,USA,130,3504\n" +
            "skylark,USA,165,3693\n" +
            "pl510,Japan,88,2130\n";

        private const string LinkedCars = "{ \"url\": \"cars.csv\", \"linked\": \"true\" }";

        private const string HorsepowerByOrigin =
            "{ \"x\": { \"field\": \"Horsepower\", \"type\": \"quantitative\" }," +
            " \"y\": { \"field\": \"Origin\", \"type\": \"nominal\" } }";

        /// <summary>A Spec that passes every check against <see cref="Cars"/>, unless given a different part.</summary>
        private static SpecFile Spec(string name, string data = LinkedCars, string encoding = HorsepowerByOrigin,
            string interaction = null) =>
            new SpecFile(name,
                "{\n" +
                "  \"data\": " + data + ",\n" +
                "  \"mark\": \"sphere\",\n" +
                "  \"encoding\": " + encoding +
                (interaction == null ? "" : ",\n  \"interaction\": " + interaction) + "\n" +
                "}");

        private static SpaceOpening Open(string csv, params SpecFile[] specs) =>
            SpaceOpener.Open("cars", new[] { "cars" }, specs, csv);

        private static string Error(string csv, params SpecFile[] specs)
        {
            var opening = Open(csv, specs);
            Assert.That(opening.SpecFiles, Is.Null, "expected the Space to stay closed");
            return opening.Error;
        }

        [Test]
        public void SpecsThatPassEveryCheck_Open()
        {
            var opening = Open(Cars, Spec("02-weight.json"), Spec("01-horsepower.json"));

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.SpecFiles, Is.EqualTo(new[] { "01-horsepower.json", "02-weight.json" }));
        }

        [Test]
        public void InvalidJson_IsAnError_GivingItsLineAndColumn()
        {
            var error = Error(Cars, new SpecFile("01-horsepower.json",
                "{\n" +
                "  \"data\": { \"url\": \"cars.csv\" }\n" +
                "  \"mark\": \"sphere\"\n" +
                "}"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: invalid JSON at line 3, column 3: expected ',' or '}'."));
        }

        [Test]
        public void EmptySpec_IsInvalidJson()
        {
            // DXR overwrites a Spec it reads as empty with a template, so this must be caught before DXR runs.
            var error = Error(Cars, new SpecFile("01-horsepower.json", ""));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: invalid JSON at line 1, column 1: expected a value but the JSON ended."));
        }

        [Test]
        public void SpecThatIsNotAJsonObject_IsAnError()
        {
            var error = Error(Cars, new SpecFile("01-horsepower.json", "[ \"cars.csv\" ]"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: a Spec must be a JSON object, but this is a list."));
        }

        [Test]
        public void UrlNamingAnotherCsv_IsAnError()
        {
            var error = Error(Cars,
                Spec("01-horsepower.json"),
                Spec("02-weight.json", data: "{ \"url\": \"trucks.csv\", \"linked\": \"true\" }"));

            Assert.That(error, Is.EqualTo(
                "02-weight.json: its data url is \"trucks.csv\", but every Spec in the cars folder must draw cars.csv."));
        }

        [Test]
        public void UrlInASubfolder_IsAnotherCsv()
        {
            // DXR links Charts only when their urls are the same string.
            var error = Error(Cars, Spec("01-horsepower.json", data: "{ \"url\": \"./cars.csv\", \"linked\": \"true\" }"));

            Assert.That(error, Does.StartWith("01-horsepower.json: its data url is \"./cars.csv\""));
        }

        [Test]
        public void NoUrl_IsAnError()
        {
            var error = Error(Cars, Spec("01-horsepower.json", data: "{ \"linked\": \"true\" }"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: it has no data url, but every Spec in the cars folder must draw cars.csv."));
        }

        [Test]
        public void NoData_IsAnError()
        {
            var error = Error(Cars, new SpecFile("01-horsepower.json", "{ \"mark\": \"sphere\" }"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: it has no data url, but every Spec in the cars folder must draw cars.csv."));
        }

        [Test]
        public void MissingDatasetCsv_IsAnError()
        {
            var opening = SpaceOpener.Open("cars", new[] { "cars" }, new[] { Spec("01-horsepower.json") }, null);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(
                "01-horsepower.json: it draws cars.csv, but there is no cars.csv in the data folder."));
        }

        private const string NotLinked =
            "01-horsepower.json: its data must declare \"linked\": \"true\", so that its Filters reach every Chart in the Space.";

        [Test]
        public void SpecNotDeclaredLinked_IsAnError()
        {
            var error = Error(Cars, Spec("01-horsepower.json", data: "{ \"url\": \"cars.csv\" }"));

            Assert.That(error, Is.EqualTo(NotLinked));
        }

        [Test]
        public void LinkedAsABooleanRatherThanTheStringTrue_IsAnError()
        {
            // DXR links a Chart only when linked is the string "true".
            var error = Error(Cars, Spec("01-horsepower.json", data: "{ \"url\": \"cars.csv\", \"linked\": true }"));

            Assert.That(error, Is.EqualTo(NotLinked));
        }

        [Test]
        public void TemporalField_IsAnError_SayingToUseOrdinal()
        {
            var error = Error(Cars, Spec("01-horsepower.json", encoding:
                "{ \"x\": { \"field\": \"Horsepower\", \"type\": \"quantitative\" }," +
                " \"color\": { \"field\": \"Name\", \"type\": \"temporal\" } }"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: Name is marked temporal, but DXR has no time scale. Mark it ordinal instead."));
        }

        [Test]
        public void BlankQuantitativeValue_IsAnError_GivingTheLineCountingTheHeader()
        {
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA,130\n" +
                "skylark,USA,\n" +
                "pl510,Japan,88\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: Horsepower is blank on line 3 of cars.csv"));
        }

        [Test]
        public void UnreadableQuantitativeValue_IsAnError_NamingTheSpecFieldAndLine()
        {
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA,130\n" +
                "skylark,USA,165\n" +
                "pl510,Japan,n/a\n",
                Spec("01-origin.json", encoding: "{ \"x\": { \"field\": \"Origin\", \"type\": \"nominal\" } }"),
                Spec("02-horsepower.json"));

            Assert.That(error, Is.EqualTo(
                "02-horsepower.json: Horsepower is \"n/a\" on line 4 of cars.csv, which DXR can't read as a number"));
        }

        [Test]
        public void ShortRowMissingAQuantitativeValue_IsBlank()
        {
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA,130\n" +
                "skylark,USA\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: Horsepower is blank on line 3 of cars.csv"));
        }

        [Test]
        public void LineNumbersCountBlankLines_AsAnEditorShowsThem()
        {
            var error = Error(
                "Name,Origin,Horsepower\r\n" +
                "chevelle,USA,130\r\n" +
                "\r\n" +
                "skylark,USA,\r\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: Horsepower is blank on line 4 of cars.csv"));
        }

        [TestCase(" ")]
        [TestCase("\t ")]
        public void LineOfOnlySpaces_IsBlank(string spaces)
        {
            // DXR skips an empty line, but reads a line of spaces as a row with no values.
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA,130\n" +
                spaces + "\n" +
                "skylark,USA,165\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: Horsepower is blank on line 3 of cars.csv"));
        }

        [Test]
        public void QuotedValueRunningOntoTheNextLine_IsAnError()
        {
            // DXR reads every line as a row, so it would read this one as two, with the columns shifted.
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA,130\n" +
                "\"sky\n" +
                "lark\",USA,165\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: the quoted value on line 3 of cars.csv runs onto the next line, but DXR reads " +
                "each line as a row."));
        }

        [Test]
        public void ThresholdFilterField_IsReadAsANumber()
        {
            // With no domain given, DXR reads every value of a threshold filter's field as a number.
            var error = Error(
                "Name,Origin,Horsepower,Weight\n" +
                "chevelle,USA,130,3504\n" +
                "skylark,USA,165,heavy\n",
                Spec("01-horsepower.json",
                    interaction: "[ { \"type\": \"toggleFilter\", \"field\": \"Origin\" }," +
                                 " { \"type\": \"thresholdFilter\", \"field\": \"Weight\" } ]"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: Weight is \"heavy\" on line 3 of cars.csv, which DXR can't read as a number"));
        }

        private static string WithOrigin(string channel) =>
            "{ \"x\": { \"field\": \"Horsepower\", \"type\": \"quantitative\" }, \"" + channel + "\": " +
            "{ \"field\": \"Origin\", \"type\": \"nominal\"";

        private const string OriginIsNotANumber =
            "01-horsepower.json: Origin is \"USA\" on line 2 of cars.csv, which DXR can't read as a number";

        [TestCase("opacity")]
        [TestCase("ydirection")]
        [TestCase("zdirection")]
        public void FieldOfAnOpacityOrDirectionChannel_IsReadAsANumber_WhateverItsType(string channel)
        {
            // DXR works out these channels' domains from every value as a number, whatever the field's type.
            var error = Error(Cars, Spec("01-horsepower.json", encoding: WithOrigin(channel) + " } }"));

            Assert.That(error, Is.EqualTo(OriginIsNotANumber));
        }

        [TestCase("opacity")]
        [TestCase("ydirection")]
        [TestCase("zdirection")]
        public void OpacityOrDirectionChannelGivenItsDomain_IsNotReadAsANumber(string channel)
        {
            var opening = Open(Cars, Spec("01-horsepower.json", encoding:
                WithOrigin(channel) + ", \"scale\": { \"domain\": [\"USA\", \"Japan\"] } } }"));

            Assert.That(opening.Error, Is.Null);
        }

        [TestCase("linear")]
        [TestCase("sequential")]
        [TestCase("none")]
        public void FieldOfAChannelWithANumericScale_IsReadAsANumber_WhateverItsType(string scale)
        {
            // Linear and sequential scales read each value as a number; with none, the value goes straight to the
            // Mark, which reads a position as a number.
            var error = Error(Cars, Spec("01-horsepower.json", encoding:
                WithOrigin("y") + ", \"scale\": { \"type\": \"" + scale + "\" } } }"));

            Assert.That(error, Is.EqualTo(OriginIsNotANumber));
        }

        [Test]
        public void ChannelDxrDoesntScale_PassesItsValuesStraightToTheMark_AsNumbers()
        {
            // DXR scales only the channels it knows; any other, such as the radialbar Mark's radius, gets no scale,
            // and the Mark reads its value as a number.
            var error = Error(Cars, Spec("01-horsepower.json", encoding: WithOrigin("radius") + " } }"));

            Assert.That(error, Is.EqualTo(OriginIsNotANumber));
        }

        [TestCase("color")]
        [TestCase("text")]
        public void ColourOrTextGoingStraightToTheMark_IsNotReadAsANumber(string channel)
        {
            // A Mark reads a colour from a name or #rgb, and text as it is.
            var opening = Open(Cars, Spec("01-horsepower.json", encoding:
                WithOrigin(channel) + ", \"scale\": { \"type\": \"none\" } } }"));

            Assert.That(opening.Error, Is.Null);
        }

        [Test]
        public void QuantitativeFieldTheCsvLacks_IsLeftToDxr()
        {
            var opening = Open(Cars, Spec("01-horsepower.json", encoding:
                "{ \"x\": { \"field\": \"Horsepowr\", \"type\": \"quantitative\" } }"));

            Assert.That(opening.Error, Is.Null);
        }

        [Test]
        public void NominalFieldWithWords_IsNotReadAsANumber()
        {
            var opening = Open(Cars, Spec("01-horsepower.json", encoding:
                "{ \"x\": { \"field\": \"Name\", \"type\": \"nominal\" }, \"y\": { \"field\": \"Origin\", \"type\": \"ordinal\" } }"));

            Assert.That(opening.Error, Is.Null);
        }

        // The cell as written in the CSV, and whether DXR's float.Parse reads it under en-US.
        [TestCase("130", true)]
        [TestCase("\"1,000\"", true)]
        [TestCase("1e3", true)]
        [TestCase("\" 5 \"", true)]
        [TestCase("-0.5", true)]
        [TestCase("\"\"", false)]
        [TestCase("\"   \"", false)]
        [TestCase("5 hp", false)]
        [TestCase("$5", false)]
        public void NumbersAreReadByDxrsRule(string cell, bool reads)
        {
            var opening = Open(
                "Name,Origin,Horsepower\n" +
                "chevelle,USA," + cell + "\n",
                Spec("01-horsepower.json"));

            Assert.That(opening.Error == null, Is.EqualTo(reads), opening.Error);
        }

        [Test]
        public void NumbersAreReadInTheCurrentCulture_AsDxrReadsThem()
        {
            // A culture made here rather than named, since Unity's Mono and .NET disagree on what fr-FR accepts.
            var commaDecimals = (CultureInfo)CultureInfo.InvariantCulture.Clone();
            commaDecimals.NumberFormat.NumberDecimalSeparator = ",";
            commaDecimals.NumberFormat.NumberGroupSeparator = "'";
            var before = Thread.CurrentThread.CurrentCulture;
            string error;
            try
            {
                Thread.CurrentThread.CurrentCulture = commaDecimals;
                error = Error(
                    "Name,Origin,Horsepower\n" +
                    "chevelle,USA,\"1,5\"\n" +
                    "skylark,USA,1.5\n",
                    Spec("01-horsepower.json"));
            }
            finally
            {
                Thread.CurrentThread.CurrentCulture = before;
            }

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: Horsepower is \"1.5\" on line 3 of cars.csv, which DXR can't read as a number"));
        }

        // Each check runs across the whole folder before the next. In the tests below the 01 Spec fails only a later
        // check and the 02 Spec only an earlier one, so the earlier check's error is the one reported.

        private const string BlankWeight =
            "Name,Origin,Horsepower,Weight\n" +
            "chevelle,USA,130,\n";

        private static SpecFile InvalidJson(string name) => new SpecFile(name, "{");

        private static SpecFile DrawsTrucks(string name) =>
            Spec(name, data: "{ \"url\": \"trucks.csv\", \"linked\": \"true\" }");

        private static SpecFile Unlinked(string name) => Spec(name, data: "{ \"url\": \"cars.csv\" }");

        private static SpecFile Temporal(string name) =>
            Spec(name, encoding: "{ \"x\": { \"field\": \"Name\", \"type\": \"temporal\" } }");

        private static SpecFile QuantitativeWeight(string name) =>
            Spec(name, encoding: "{ \"x\": { \"field\": \"Weight\", \"type\": \"quantitative\" } }");

        [Test]
        public void JsonIsCheckedInEverySpec_BeforeAnyUrl()
        {
            var error = Error(BlankWeight, DrawsTrucks("01-earlier.json"), InvalidJson("02-later.json"));

            Assert.That(error, Does.StartWith("02-later.json: invalid JSON at"));
        }

        [Test]
        public void UrlIsCheckedInEverySpec_BeforeLinked()
        {
            var error = Error(BlankWeight, Unlinked("01-earlier.json"), DrawsTrucks("02-later.json"));

            Assert.That(error, Does.StartWith("02-later.json: its data url is \"trucks.csv\""));
        }

        [Test]
        public void LinkedIsCheckedInEverySpec_BeforeTemporal()
        {
            var error = Error(BlankWeight, Temporal("01-earlier.json"), Unlinked("02-later.json"));

            Assert.That(error, Does.StartWith("02-later.json: its data must declare \"linked\""));
        }

        [Test]
        public void TemporalIsCheckedInEverySpec_BeforeAnyValue()
        {
            var error = Error(BlankWeight, QuantitativeWeight("01-earlier.json"), Temporal("02-later.json"));

            Assert.That(error, Does.StartWith("02-later.json: Name is marked temporal"));
        }

        [Test]
        public void OnlyTheFirstFailureIsReported()
        {
            var error = Error(
                "Name,Origin,Horsepower,Weight\n" +
                "chevelle,USA,,\n",
                Spec("02-weight.json", encoding: "{ \"x\": { \"field\": \"Weight\", \"type\": \"quantitative\" } }"),
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo("01-horsepower.json: Horsepower is blank on line 2 of cars.csv"));
        }

        [Test]
        public void CsvThatCantBeRead_IsAnError()
        {
            var error = Error(
                "Name,Origin,Horsepower\n" +
                "\"chevelle,USA,130\n",
                Spec("01-horsepower.json"));

            Assert.That(error, Is.EqualTo(
                "01-horsepower.json: cars.csv can't be read: the quote opened on line 2 is never closed."));
        }
    }
}
