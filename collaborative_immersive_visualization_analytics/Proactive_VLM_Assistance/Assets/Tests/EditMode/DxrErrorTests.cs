using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// An exception DXR throws while building a Chart, as Unity logs it, shown as <c>&lt;spec file&gt;: &lt;DXR's
    /// message&gt;</c>.
    /// </summary>
    public class DxrErrorTests
    {
        [Test]
        public void NamesTheSpec_ThenDxrsMessage()
        {
            Assert.That(DxrError.For("02-unknown-mark.json", "Exception: Cannot load mark pyramid"),
                Is.EqualTo("02-unknown-mark.json: Cannot load mark pyramid"));
        }

        [Test]
        public void DropsWhicheverExceptionTypeUnityNames_KeepingColonsInTheMessage()
        {
            Assert.That(DxrError.For("01-region.json", "UnityException: Tag: DxRVis is not defined."),
                Is.EqualTo("01-region.json: Tag: DxRVis is not defined."));
            Assert.That(DxrError.For("03-units.json", "FormatException: Input string was not in a correct format."),
                Is.EqualTo("03-units.json: Input string was not in a correct format."));
        }
    }
}
