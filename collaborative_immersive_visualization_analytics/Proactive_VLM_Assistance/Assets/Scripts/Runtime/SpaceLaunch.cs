using System;
using System.IO;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// What the Space scene opens: the command line it reads <c>--dataset</c> and the session flags from, the folders
    /// holding the Dataset CSVs and the Spec folders, the default folder for session folders, and the clock the
    /// session keeps. Each defaults to the real app's; tests override them to open fixture Spaces, and to move the
    /// session's clock by hand.
    /// </summary>
    public static class SpaceLaunch
    {
        /// <summary>The one scene, which opens the Space when it starts.</summary>
        public const string SceneName = "Space";

        private const string DatasetFlag = "--dataset";

        private static string[] _args;
        private static string _dataRoot;
        private static string _specsRoot;
        private static string _defaultRecordings;
        private static ISessionClock _clock;

        /// <summary>The command line; by default the app's own.</summary>
        public static string[] Args
        {
            get => _args ?? Environment.GetCommandLineArgs();
            set => _args = value;
        }

        /// <summary>The folder DXR reads Dataset CSVs from; by default <c>StreamingAssets/DxRData</c>.</summary>
        public static string DataRoot
        {
            get => _dataRoot ?? Path.Combine(Application.streamingAssetsPath, "DxRData");
            set => _dataRoot = value;
        }

        /// <summary>The folder holding one Spec folder per Dataset; by default <c>StreamingAssets/DxRSpecs</c>.</summary>
        public static string SpecsRoot
        {
            get => _specsRoot ?? Path.Combine(Application.streamingAssetsPath, "DxRSpecs");
            set => _specsRoot = value;
        }

        /// <summary>
        /// The folder session folders go in without <c>--recordings</c>; by default <c>Recordings/</c> beside
        /// <c>Assets/</c> in the editor, or beside the app's data folder in a build.
        /// </summary>
        public static string DefaultRecordings
        {
            get => _defaultRecordings ?? Path.Combine(Path.GetDirectoryName(Application.dataPath), "Recordings");
            set => _defaultRecordings = value;
        }

        /// <summary>
        /// The clock a session opened now keeps, read once as it opens; by default a new
        /// <see cref="StopwatchClock"/>, started then.
        /// </summary>
        public static ISessionClock Clock
        {
            get => _clock ?? new StopwatchClock();
            set => _clock = value;
        }

        /// <summary>
        /// The session's launch flags: <c>--recordings</c>, <c>--session</c>, <c>--condition</c> and the thresholds.
        /// </summary>
        public static SessionSettings Session => SessionSettings.FromArgs(Args);

        /// <summary>
        /// The folder this session's folder goes in: <c>--recordings</c>'s, or <see cref="DefaultRecordings"/>.
        /// </summary>
        public static string Recordings => Path.GetFullPath(Session.Recordings ?? DefaultRecordings);

        /// <summary>The name after <c>--dataset</c>, or null when the flag is absent or has no name.</summary>
        public static string Dataset
        {
            get
            {
                var args = Args;
                for (var i = 0; i < args.Length - 1; i++)
                    if (args[i] == DatasetFlag) return args[i + 1];
                return null;
            }
        }

        /// <summary>Goes back to the app's own command line, folders and clock.</summary>
        public static void Reset()
        {
            _args = null;
            _dataRoot = null;
            _specsRoot = null;
            _defaultRecordings = null;
            _clock = null;
        }
    }
}
