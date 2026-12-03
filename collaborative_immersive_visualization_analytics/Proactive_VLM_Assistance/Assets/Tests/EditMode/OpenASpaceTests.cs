using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>Opening the Space for a <c>--dataset</c>: which Specs it builds, in what order, or its one error.</summary>
    public class OpenASpaceTests
    {
        private static readonly string[] Folders = { "sales", "iris" };

        private const string NoCsv = null;

        private const string Sales = "Region,Revenue\nWest,10\n";

        private static SpecFile Spec(string name) =>
            new SpecFile(name, "{ \"data\": { \"url\": \"sales.csv\", \"linked\": \"true\" }, \"mark\": \"sphere\" }");

        [Test]
        public void SpecsAreBuiltInOrdinalFilenameOrder()
        {
            var opening = SpaceOpener.Open("sales", Folders,
                new[] { Spec("10-units.json"), Spec("02-revenue.json"), Spec("01-region.json"), Spec("B.json"), Spec("a.json") }, Sales);

            Assert.That(opening.Error, Is.Null);
            Assert.That(opening.SpecFiles,
                Is.EqualTo(new[] { "01-region.json", "02-revenue.json", "10-units.json", "B.json", "a.json" }));
        }

        [Test]
        public void NoDataset_ListsTheSpecFolders()
        {
            var opening = SpaceOpener.Open(null, Folders, Enumerable.Empty<SpecFile>(), NoCsv);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(
                "No --dataset was given. Launch with --dataset <name>, where <name> is one of the Spec folders: iris, sales."));
        }

        [Test]
        public void NoSpecFoldersAtAll_SaysSo()
        {
            var opening = SpaceOpener.Open("sales", new string[0], Enumerable.Empty<SpecFile>(), NoCsv);

            Assert.That(opening.Error, Is.EqualTo(
                "There is no Spec folder named \"sales\". The Spec folders are: (none)."));
        }

        [Test]
        public void UnknownDataset_ListsTheSpecFoldersThatExist()
        {
            var opening = SpaceOpener.Open("Sales", Folders, Enumerable.Empty<SpecFile>(), NoCsv);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(
                "There is no Spec folder named \"Sales\". The Spec folders are: iris, sales."));
        }

        [Test]
        public void EmptySpecFolder_IsAnError()
        {
            var opening = SpaceOpener.Open("iris", Folders, Enumerable.Empty<SpecFile>(), NoCsv);

            Assert.That(opening.SpecFiles, Is.Null);
            Assert.That(opening.Error, Is.EqualTo(
                "The Spec folder \"iris\" has no Specs. Add one .json Spec per Chart to it."));
        }
    }
}
