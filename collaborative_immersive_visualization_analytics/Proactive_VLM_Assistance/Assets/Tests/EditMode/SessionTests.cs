using System;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What identifies a session and lets it be reproduced: its folder's name, and its <c>session.json</c>.
    /// </summary>
    public class SessionTests
    {
        private static readonly DateTime Started =
            new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc).AddTicks(1234560);

        private static readonly SpecFile[] Specs =
        {
            new SpecFile("01-petals.json", "{ \"mark\": \"point\" }\n"),
            new SpecFile("02-bars.json", "{ \"mark\": \"bar\" }\n"),
        };

        [Test]
        public void SessionJson_RecordsEverythingNeededToReproduceTheSession()
        {
            var settings = SessionSettings.FromArgs(new[] { "--session", "P07", "--pause-threshold", "4.5" });
            var datasetSettings = new SpecFile("_settings.json", "{ \"identifierFields\": [\"Id\"] }\n");
            var session = new Session("Iris", Specs, datasetSettings, new[] { "Id" }, settings, "0f351b1c0ffee",
                Started);

            Assert.That(session.ToJson(), Is.EqualTo(
                "{\n" +
                "  \"session_id\": \"P07\",\n" +
                "  \"dataset\": \"Iris\",\n" +
                "  \"condition\": \"none\",\n" +
                "  \"sidecar\": null,\n" +
                "  \"model\": null,\n" +
                "  \"started_utc\": \"2026-10-23T20:46:05.123456Z\",\n" +
                "  \"app_commit\": \"0f351b1c0ffee\",\n" +
                "  \"specs\": [\n" +
                "    {\n" +
                "      \"file\": \"01-petals.json\",\n" +
                "      \"sha256\": \"a80ad5a1a20bad89ecd7b6cbead46c2db421de4811433783a66ce73acc50f27d\"\n" +
                "    },\n" +
                "    {\n" +
                "      \"file\": \"02-bars.json\",\n" +
                "      \"sha256\": \"e4bcb5c8a8aa61dd881cfe04cda41f5a5c58086b8af7765e1b8521455a63f48b\"\n" +
                "    }\n" +
                "  ],\n" +
                "  \"dataset_settings\": {\n" +
                "    \"file\": \"_settings.json\",\n" +
                "    \"sha256\": \"0de82df45f7cf7a054fbbf565f0dbd8e60de4768467a4c5144b7616944a677bf\"\n" +
                "  },\n" +
                "  \"identifier_fields\": [\"Id\"],\n" +
                "  \"analysis_goal\": null,\n" +
                "  \"thresholds\": {\n" +
                "    \"dwell_seconds\": 0.8,\n" +
                "    \"flicker_gap_seconds\": 0.3,\n" +
                "    \"chart_visit_seconds\": 1.5,\n" +
                "    \"pause_seconds\": 4.5\n" +
                "  }\n" +
                "}\n"));
        }

        [Test]
        public void SessionJson_WithNoSessionId_RecordsNull_AndTheConditionByItsFlagName_AndTheSidecarItCalls()
        {
            var settings = SessionSettings.FromArgs(new[] { "--condition", "proactive" });
            var json = new Session("Iris", Specs, null, new string[0], settings, "unknown", Started).ToJson();

            Assert.That(json, Does.StartWith("{\n  \"session_id\": null,\n  \"dataset\": \"Iris\",\n" +
                                             "  \"condition\": \"proactive\",\n" +
                                             "  \"sidecar\": \"http://127.0.0.1:8765\",\n"));
        }

        [Test]
        public void TheOldDesignsFlags_AreNoLongerRead_NorRecorded()
        {
            var settings = SessionSettings.FromArgs(new[] { "--card-spacing", "30", "--row-recurrence-gap", "8" });
            var json = new Session("Iris", Specs, null, new string[0], settings, "unknown", Started).ToJson();

            Assert.That(settings.Error, Is.Null);
            Assert.That(json, Does.Not.Contain("card_spacing").And.Not.Contain("row_recurrence"));
        }

        [Test]
        public void SessionJson_UnderProactive_RecordsTheCondition_TheSidecarItCalls_AndThePauseThreshold()
        {
            var settings = SessionSettings.FromArgs(new[] { "--condition", "proactive", "--pause-threshold", "4" });
            var json = new Session("Iris", Specs, null, new string[0], settings, "unknown", Started).ToJson();

            Assert.That(settings.CallsSidecar, Is.True);
            Assert.That(json, Does.Contain("  \"condition\": \"proactive\",\n" +
                                           "  \"sidecar\": \"http://127.0.0.1:8765\",\n"));
            Assert.That(json, Does.Contain("    \"pause_seconds\": 4\n"));
        }

        [Test]
        public void SessionJson_RecordsTheModelAndItsSettings_AsTheSidecarGaveThem()
        {
            var settings = SessionSettings.FromArgs(new[] { "--condition", "proactive" });
            var model = "{\"base_url\":\"http://127.0.0.1:8000/v1\",\"model\":\"Qwen/Qwen3.5-9B\",\"samples\":1," +
                        "\"enable_thinking\":false,\"temperature\":0.7}";
            var json = new Session("Iris", Specs, null, new string[0], settings, "unknown", Started, model).ToJson();

            Assert.That(json, Does.Contain(
                "  \"sidecar\": \"http://127.0.0.1:8765\",\n" +
                "  \"model\": {\n" +
                "    \"base_url\": \"http://127.0.0.1:8000/v1\",\n" +
                "    \"model\": \"Qwen/Qwen3.5-9B\",\n" +
                "    \"samples\": 1,\n" +
                "    \"enable_thinking\": false,\n" +
                "    \"temperature\": 0.7\n" +
                "  },\n" +
                "  \"started_utc\": "));
        }

        [Test]
        public void SessionJson_ForADatasetWithNoSettingsFile_RecordsNoSettings_AndNoIdentifierFields()
        {
            var json = new Session("Iris", Specs, null, new string[0], SessionSettings.FromArgs(new string[0]),
                "unknown", Started).ToJson();

            Assert.That(json, Does.Contain("  ],\n  \"dataset_settings\": null,\n  \"identifier_fields\": [],\n" +
                                           "  \"analysis_goal\": null,\n  \"thresholds\": {\n"));
        }

        [Test]
        public void Folder_IsNamedByItsStartInUtc_ThenItsDataset()
        {
            Assert.That(Session.FolderName(Started, "Iris", new string[0]), Is.EqualTo("2026-10-23T20-46-05Z_Iris"));
        }

        [Test]
        public void Folder_NeverTakesTheNameOfOneThatExists()
        {
            var taken = new[] { "2026-10-23T20-46-05Z_Iris", "2026-10-23T20-46-05Z_Iris-2" };

            Assert.That(Session.FolderName(Started, "Iris", taken), Is.EqualTo("2026-10-23T20-46-05Z_Iris-3"));
        }
    }
}
