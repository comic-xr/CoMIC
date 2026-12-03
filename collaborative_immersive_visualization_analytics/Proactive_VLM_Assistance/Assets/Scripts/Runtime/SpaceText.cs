using System.Text;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>Text placed in the Space, drawn with Unity's built-in font so no font asset is needed.</summary>
    public static class SpaceText
    {
        public static TextMesh Create(string name, Transform parent, float lineHeight)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            var font = Resources.GetBuiltinResource<Font>("Arial.ttf");
            var text = go.AddComponent<TextMesh>();
            text.font = font;
            text.fontSize = 64;
            // A TextMesh line is roughly characterSize * fontSize / 10 units tall.
            text.characterSize = lineHeight * 10f / text.fontSize;
            text.anchor = TextAnchor.LowerCenter;
            text.alignment = TextAlignment.Center;
            text.color = SpaceColors.Text;
            go.GetComponent<MeshRenderer>().sharedMaterial = font.material;
            return text;
        }

        /// <summary>
        /// Breaks <paramref name="text"/> at spaces into lines of at most <paramref name="columns"/> characters,
        /// since a TextMesh never wraps. A word longer than a line, such as a path, gets a line of its own.
        /// </summary>
        public static string Wrap(string text, int columns)
        {
            var wrapped = new StringBuilder();
            var lineLength = 0;
            foreach (var word in text.Split(' '))
            {
                if (lineLength > 0 && lineLength + 1 + word.Length > columns)
                {
                    wrapped.Append('\n');
                    lineLength = 0;
                }
                else if (lineLength > 0)
                {
                    wrapped.Append(' ');
                    lineLength++;
                }

                wrapped.Append(word);
                lineLength += word.Length;
            }

            return wrapped.ToString();
        }
    }
}
