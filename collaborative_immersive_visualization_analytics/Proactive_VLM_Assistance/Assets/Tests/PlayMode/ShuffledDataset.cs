using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A copy of a Dataset's CSV with its rows shuffled once, by a seed, for the offer eval's case writer (#101): row
    /// numbers then say nothing about the order the Dataset lists its rows in, such as Iris's, by species. Each row
    /// keeps every value, its identifier among them; only its row number changes. The Dataset's own CSV is only read.
    /// </summary>
    public static class ShuffledDataset
    {
        /// <summary>
        /// Writes <c><paramref name="dataset"/>.csv</c> from <paramref name="dataRoot"/>, its rows shuffled by
        /// <paramref name="seed"/>, into a new temporary folder, and returns that folder, to open the Space from as its
        /// data folder. The same seed gives the same order each time: a Fisher-Yates shuffle, from the last row down,
        /// drawing from <see cref="Random"/> seeded with it.
        /// </summary>
        public static string Copy(string dataRoot, string dataset, int seed)
        {
            var name = dataset + ".csv";
            var lines = File.ReadAllLines(Path.Combine(dataRoot, name));
            var rows = lines.Skip(1).Where(line => line.Length > 0).ToArray();
            var random = new Random(seed);
            for (var i = rows.Length - 1; i > 0; i--)
            {
                var j = random.Next(i + 1);
                (rows[i], rows[j]) = (rows[j], rows[i]);
            }

            var folder = Path.Combine(Path.GetTempPath(), "proactive-vlm-tests", Path.GetRandomFileName());
            Directory.CreateDirectory(folder);
            File.WriteAllText(Path.Combine(folder, name),
                string.Concat(new[] { lines[0] }.Concat(rows).Select(line => line + "\n")), new UTF8Encoding(false));
            return folder;
        }

        /// <summary>
        /// Moves rows in the shuffled copy of <paramref name="dataset"/> in <paramref name="copy"/>, a folder
        /// <see cref="Copy"/> made, for a minimal pair's member (#132): each row whose <paramref name="identifier"/>
        /// is a key of <paramref name="moves"/> gets that key's value as its <paramref name="field"/>; every other
        /// value, and every other row, stays, and so does the order of the rows. Gives each move made, in the order of
        /// the rows: the row's number, its identifier, and its value before and after. An identifier no row holds,
        /// or more than one does, fails.
        /// </summary>
        public static (int Row, string Id, string From, string To)[] Move(string copy, string dataset,
            string identifier, string field, IReadOnlyDictionary<string, string> moves)
        {
            var path = Path.Combine(copy, dataset + ".csv");
            var lines = File.ReadAllLines(path);
            var header = lines[0].Split(',');
            var id = Array.IndexOf(header, identifier);
            var at = Array.IndexOf(header, field);
            if (id < 0 || at < 0) throw new ArgumentException(dataset + " has no " + identifier + " or " + field);
            var rows = lines.Skip(1).Where(line => line.Length > 0).Select(line => line.Split(',')).ToArray();
            foreach (var key in moves.Keys)
                if (rows.Count(values => values[id] == key) != 1)
                    throw new ArgumentException("no single row of " + dataset + " has " + identifier + " " + key);
            var made = new List<(int, string, string, string)>();
            for (var row = 0; row < rows.Length; row++)
            {
                if (!moves.TryGetValue(rows[row][id], out var to)) continue;
                made.Add((row, rows[row][id], rows[row][at], to));
                rows[row][at] = to;
            }

            File.WriteAllText(path, string.Concat(new[] { lines[0] }.Concat(rows.Select(values => string.Join(",",
                values))).Select(line => line + "\n")), new UTF8Encoding(false));
            return made.ToArray();
        }
    }
}
