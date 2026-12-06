using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Reading a session's launch flags: where its folder goes, its name, its condition and its thresholds, each with
    /// its default when the flag is absent; or the one error a bad flag gives.
    /// </summary>
    public class SessionSettingsTests
    {
        private static SessionSettings Read(params string[] args)
        {
            var settings = SessionSettings.FromArgs(args);
            Assert.That(settings.Error, Is.Null);
            return settings;
        }

        [Test]
        public void NoFlags_GiveTheDefaults()
        {
            var settings = Read("Unity.exe", "--dataset", "Iris");

            Assert.That(settings.Recordings, Is.Null, "null means the default Recordings/ folder");
            Assert.That(settings.SessionId, Is.Null);
            Assert.That(settings.Condition, Is.EqualTo(Condition.None));
            Assert.That(settings.Thresholds.DwellSeconds, Is.EqualTo(0.8));
            Assert.That(settings.Thresholds.FlickerGapSeconds, Is.EqualTo(0.3));
            Assert.That(settings.Thresholds.ChartVisitSeconds, Is.EqualTo(1.5));
            Assert.That(settings.Thresholds.PauseSeconds, Is.EqualTo(3.0));
            Assert.That(settings.SidecarUrl, Is.EqualTo("http://127.0.0.1:8765"));
        }

        [Test]
        public void EveryFlag_OverridesItsDefault()
        {
            var settings = Read("Unity.exe", "--recordings", @"D:\Study\Sessions", "--session", "P07-iris",
                "--condition", "proactive", "--dwell-threshold", "1.2", "--flicker-gap", "0.25",
                "--chart-visit-threshold", "2", "--pause-threshold", "4.5",
                "--sidecar", "http://localhost:9000", "--dataset", "Iris");

            Assert.That(settings.Recordings, Is.EqualTo(@"D:\Study\Sessions"));
            Assert.That(settings.SessionId, Is.EqualTo("P07-iris"));
            Assert.That(settings.Condition, Is.EqualTo(Condition.Proactive));
            Assert.That(settings.Thresholds.DwellSeconds, Is.EqualTo(1.2));
            Assert.That(settings.Thresholds.FlickerGapSeconds, Is.EqualTo(0.25));
            Assert.That(settings.Thresholds.ChartVisitSeconds, Is.EqualTo(2.0));
            Assert.That(settings.Thresholds.PauseSeconds, Is.EqualTo(4.5));
            Assert.That(settings.SidecarUrl, Is.EqualTo("http://localhost:9000"));
        }

        [TestCase("http://127.0.0.1:8765/", "http://127.0.0.1:8765")]
        [TestCase("http://127.0.0.1:8765//", "http://127.0.0.1:8765")]
        [TestCase("https://127.0.0.1:8765", "https://127.0.0.1:8765")]
        public void SidecarUrl_IsKeptWithoutATrailingSlash_SoPathsJoinOnIt(string given, string url)
        {
            Assert.That(Read("--sidecar", given).SidecarUrl, Is.EqualTo(url));
        }

        [TestCase("none", Condition.None)]
        [TestCase("proactive", Condition.Proactive)]
        public void Condition_IsReadByName(string name, Condition condition)
        {
            Assert.That(Read("--condition", name).Condition, Is.EqualTo(condition));
        }

        [Test]
        public void ThresholdsReadTheSameInEveryCulture()
        {
            var culture = System.Threading.Thread.CurrentThread.CurrentCulture;
            System.Threading.Thread.CurrentThread.CurrentCulture = new System.Globalization.CultureInfo("de-DE");
            try
            {
                Assert.That(Read("--dwell-threshold", "1.5").Thresholds.DwellSeconds, Is.EqualTo(1.5));
            }
            finally
            {
                System.Threading.Thread.CurrentThread.CurrentCulture = culture;
            }
        }

        [TestCase(new[] { "--condition", "agent" }, "--condition must be none or proactive, not \"agent\".")]
        [TestCase(new[] { "--condition", "template" }, "--condition must be none or proactive, not \"template\".")]
        [TestCase(new[] { "--condition", "linker" }, "--condition must be none or proactive, not \"linker\".")]
        [TestCase(new[] { "--dwell-threshold", "long" },
            "--dwell-threshold must be a number of seconds, 0 or more (such as 0.8), not \"long\".")]
        [TestCase(new[] { "--flicker-gap", "-0.1" },
            "--flicker-gap must be a number of seconds, 0 or more (such as 0.3), not \"-0.1\".")]
        [TestCase(new[] { "--chart-visit-threshold", "NaN" },
            "--chart-visit-threshold must be a number of seconds, 0 or more (such as 1.5), not \"NaN\".")]
        [TestCase(new[] { "--pause-threshold", "long" },
            "--pause-threshold must be a number of seconds, 0 or more (such as 3), not \"long\".")]
        [TestCase(new[] { "--pause-threshold", "-1" },
            "--pause-threshold must be a number of seconds, 0 or more (such as 3), not \"-1\".")]
        [TestCase(new[] { "--sidecar", "127.0.0.1:8765" },
            "--sidecar must be an http URL, such as http://127.0.0.1:8765, not \"127.0.0.1:8765\".")]
        [TestCase(new[] { "--sidecar", "ftp://127.0.0.1" },
            "--sidecar must be an http URL, such as http://127.0.0.1:8765, not \"ftp://127.0.0.1\".")]
        [TestCase(new[] { "--sidecar", "http://127.0.0.1:8765/agent?x=1" },
            "--sidecar must be an http URL, such as http://127.0.0.1:8765, not \"http://127.0.0.1:8765/agent?x=1\".")]
        [TestCase(new[] { "--dataset", "Iris", "--session" }, "--session needs a value after it.")]
        [TestCase(new[] { "--recordings", "--session", "P07" }, "--recordings needs a value after it.")]
        public void BadFlag_IsTheError(string[] args, string error)
        {
            Assert.That(SessionSettings.FromArgs(args).Error, Is.EqualTo(error));
        }

        [Test]
        public void TheFirstBadFlag_IsTheOnlyError()
        {
            var settings = SessionSettings.FromArgs(new[] { "--condition", "agent", "--pause-threshold", "soon" });

            Assert.That(settings.Error,
                Is.EqualTo("--condition must be none or proactive, not \"agent\"."));
        }
    }
}
