using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using NUnit.Framework;

namespace ProactiveVLM.Tests
{
    /// <summary>The golden contract files in <c>tests/contract/</c>, which the sidecar's tests read.</summary>
    internal static class Golden
    {
        /// <summary>
        /// Writes <paramref name="json"/> to <c>tests/contract/&lt;folder&gt;/&lt;name&gt;</c>, with a final line break. It
        /// fails if the file held something else, so a change to the form fails here too until the new file is committed.
        /// </summary>
        public static void Write(string folder, string name, string json)
        {
            var directory = Folder(folder);
            Directory.CreateDirectory(directory);
            var path = Path.Combine(directory, name);
            var text = json + "\n";
            var before = File.Exists(path) ? File.ReadAllText(path).Replace("\r\n", "\n") : null;
            File.WriteAllText(path, text, new UTF8Encoding(false));
            if (before != null)
                Assert.That(text, Is.EqualTo(before),
                    name + " has changed. If its form changed on purpose, commit the new file, and change the sidecar " +
                    "to match.");
        }

        /// <summary><c>tests/contract/&lt;folder&gt;</c>, from this file, three folders below the repo's root.</summary>
        private static string Folder(string folder, [CallerFilePath] string here = "") =>
            Path.GetFullPath(Path.Combine(Path.GetDirectoryName(here), "..", "..", "..", "tests", "contract", folder));
    }
}
