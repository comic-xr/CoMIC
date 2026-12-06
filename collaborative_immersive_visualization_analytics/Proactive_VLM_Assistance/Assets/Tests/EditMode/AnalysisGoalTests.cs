using System;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A Dataset's Analysis Goal (ADR 0008): written by a researcher in the settings file beside its Specs, recorded
    /// in <c>session.json</c>, and given to the agent in every request's Space description.
    /// </summary>
    public class AnalysisGoalTests
    {
        private const string Goal = "Look for what sets the iris species apart from one another.";

        private static readonly string[] Folders = { "iris" };

        private const string Iris = "Id,SepalLengthCm,Species\n1,5.1,Iris-setosa\n2,4.9,Iris-setosa\n";

        private static SpaceOpening Open(string settings) =>
            SpaceOpener.Open("iris", Folders,
                new[]
                {
                    new SpecFile("01-sepals.json",
                        "{ \"data\": { \"url\": \"iris.csv\", \"linked\": \"true\" }, \"mark\": \"sphere\" }"),
                    new SpecFile("_settings.json", settings),
                }, Iris);

        [Test]
        public void SettingsFile_StatesTheAnalysisGoal_BesideTheIdentifierFields()
        {
            var opening = Open("{ \"identifierFields\": [\"Id\"], \"analysisGoal\": \"" + Goal + "\" }");

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.AnalysisGoal, Is.EqualTo(Goal));
            Assert.That(opening.IdentifierFields, Is.EqualTo(new[] { "Id" }));
        }

        [Test]
        public void SettingsFileWithNoAnalysisGoal_OpensWithNone()
        {
            var opening = Open("{ \"identifierFields\": [\"Id\"] }");

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.AnalysisGoal, Is.Null);
        }

        [Test]
        public void NoSettingsFile_OpensWithNoAnalysisGoal()
        {
            var opening = SpaceOpener.Open("iris", Folders,
                new[]
                {
                    new SpecFile("01-sepals.json",
                        "{ \"data\": { \"url\": \"iris.csv\", \"linked\": \"true\" }, \"mark\": \"sphere\" }"),
                }, Iris);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.AnalysisGoal, Is.Null);
        }

        [TestCase("{ \"analysisGoal\": 3 }", "_settings.json: analysisGoal must be text, but it is a number.")]
        [TestCase("{ \"analysisGoal\": [\"Look\"] }", "_settings.json: analysisGoal must be text, but it is a list.")]
        [TestCase("{ \"analysisGoal\": \"  \" }", "_settings.json: analysisGoal must be text, but it is blank.")]
        public void MalformedAnalysisGoal_StopsTheSpace_NamingTheFile(string settings, string error)
        {
            var opening = Open(settings);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(error));
        }

        [Test]
        public void SessionJson_RecordsTheAnalysisGoal_AfterTheIdentifierFields()
        {
            var json = new Session("Iris", new[] { new SpecFile("01.json", "{}") }, null, new[] { "Id" },
                SessionSettings.FromArgs(new string[0]), "unknown", new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc),
                analysisGoal: Goal).ToJson();

            Assert.That(json, Does.Contain(
                "  \"identifier_fields\": [\"Id\"],\n  \"analysis_goal\": \"" + Goal + "\",\n  \"thresholds\": {\n"));
        }

        [Test]
        public void AMomentsRequest_GivesTheAgentTheAnalysisGoal_InTheSpaceDescription()
        {
            var request = new OfferSession(analysisGoal: Goal).Play(Opened(), Faced(1, Bars)).Until(6).Reached.Last();

            Assert.That(request.ToJson(), Does.Contain(
                "\"identifier_fields\":[\"Id\"],\"analysis_goal\":\"" + Goal + "\",\"charts\":["));
        }
    }
}
