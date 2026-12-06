using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A Dataset's Identifier Fields, read when its Space opens from the settings file beside its Specs,
    /// <c>_settings.json</c>, and checked against the Dataset's columns.
    /// </summary>
    public class IdentifierFieldsTests
    {
        private static readonly string[] Folders = { "iris" };

        private const string Iris = "Id,SepalLengthCm,Species\n1,5.1,Iris-setosa\n2,4.9,Iris-setosa\n";

        private static SpecFile Spec(string name) =>
            new SpecFile(name, "{ \"data\": { \"url\": \"iris.csv\", \"linked\": \"true\" }, \"mark\": \"sphere\" }");

        private static SpecFile Settings(string text) => new SpecFile("_settings.json", text);

        [Test]
        public void SettingsFile_NamesTheIdentifierFields()
        {
            var opening = SpaceOpener.Open("iris", Folders,
                new[] { Spec("01-sepals.json"), Settings("{ \"identifierFields\": [\"Id\"] }") }, Iris);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.IdentifierFields, Is.EqualTo(new[] { "Id" }));
        }

        [Test]
        public void SettingsFile_IsKeptWithTheOpening_SoTheSessionCanRecordIt()
        {
            var settings = Settings("{ \"identifierFields\": [\"Id\"] }");
            var opening = SpaceOpener.Open("iris", Folders, new[] { Spec("01-sepals.json"), settings }, Iris);

            Assert.That(opening.SettingsFile, Is.SameAs(settings));
        }

        [Test]
        public void NoSettingsFile_OpensAsBefore_WithNoIdentifierFields()
        {
            var opening = SpaceOpener.Open("iris", Folders, new[] { Spec("01-sepals.json") }, Iris);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.SpecFiles, Is.EqualTo(new[] { "01-sepals.json" }));
            Assert.That(opening.IdentifierFields, Is.Empty);
            Assert.That(opening.SettingsFile, Is.Null);
        }

        [Test]
        public void IdentifierFieldThatIsNotAColumn_StopsTheSpace_NamingTheFileAndTheField()
        {
            var opening = SpaceOpener.Open("iris", Folders,
                new[] { Spec("01-sepals.json"), Settings("{ \"identifierFields\": [\"Id\", \"FlowerId\"] }") }, Iris);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(
                "_settings.json: the Identifier Field FlowerId is not a column of iris.csv, whose columns are " +
                "Id, SepalLengthCm, Species."));
        }

        [TestCase("{ \"identifierFields\": [\"Id\" }",
            "_settings.json: invalid JSON at line 1, column 29: expected ',' or ']'.")]
        [TestCase("[\"Id\"]",
            "_settings.json: the settings must be a JSON object, but this is a list.")]
        [TestCase("{ \"identifierFields\": \"Id\" }",
            "_settings.json: identifierFields must be a list of field names, but it is a string.")]
        [TestCase("{ \"identifierFields\": [\"Id\", 2] }",
            "_settings.json: identifierFields must be a list of field names, but it holds a number.")]
        [TestCase("{ \"identifierField\": [\"Id\"] }",
            "_settings.json: there is no setting named \"identifierField\". The settings are identifierFields and " +
            "analysisGoal.")]
        public void MalformedSettingsFile_StopsTheSpace_NamingTheFile(string text, string error)
        {
            var opening = SpaceOpener.Open("iris", Folders, new[] { Spec("01-sepals.json"), Settings(text) }, Iris);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(error));
        }

        [Test]
        public void SettingsFileWithNoIdentifierFields_OpensWithNone()
        {
            var opening = SpaceOpener.Open("iris", Folders, new[] { Spec("01-sepals.json"), Settings("{ }") }, Iris);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.IdentifierFields, Is.Empty);
        }

        [Test]
        public void UnderscoreFilesAmongSpecs_AreNeverSpecs()
        {
            // Neither is a Spec, so neither is checked as one: _notes.json isn't even JSON.
            var opening = SpaceOpener.Open("iris", Folders,
                new[]
                {
                    Spec("02-petals.json"), Settings("{ \"identifierFields\": [\"Id\"] }"),
                    new SpecFile("_notes.json", "not JSON"), Spec("01-sepals.json"),
                }, Iris);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.SpecFiles, Is.EqualTo(new[] { "01-sepals.json", "02-petals.json" }));
        }

        [Test]
        public void FolderWithOnlyASettingsFile_HasNoSpecs()
        {
            var opening = SpaceOpener.Open("iris", Folders, new[] { Settings("{ \"identifierFields\": [\"Id\"] }") },
                Iris);

            Assert.That(opening.Error, Is.EqualTo(
                "The Spec folder \"iris\" has no Specs. Add one .json Spec per Chart to it."));
        }
    }
}
