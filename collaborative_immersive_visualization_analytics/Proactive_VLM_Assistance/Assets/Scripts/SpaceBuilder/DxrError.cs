using System.Text.RegularExpressions;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// An exception DXR threw while building a Chart, said as <c>&lt;spec file&gt;: &lt;DXR's message&gt;</c>, so the
    /// researcher knows which Spec DXR rejected.
    /// </summary>
    public static class DxrError
    {
        /// <summary>The exception type Unity puts before the message, such as <c>FormatException: </c>.</summary>
        private static readonly Regex ExceptionType = new Regex(@"^[\w.]*Exception: ");

        /// <param name="specFile">The file name of the Spec whose Chart was building.</param>
        /// <param name="loggedException">The exception as Unity logs it: <c>&lt;type&gt;: &lt;message&gt;</c>.</param>
        public static string For(string specFile, string loggedException) =>
            specFile + ": " + ExceptionType.Replace(loggedException, "", 1);
    }
}
