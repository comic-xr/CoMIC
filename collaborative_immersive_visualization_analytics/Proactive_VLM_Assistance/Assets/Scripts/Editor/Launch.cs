using UnityEditor;
using UnityEditor.SceneManagement;

namespace ProactiveVLM.Editor
{
    /// <summary>
    /// Opens the Space from the command line, for <c>-executeMethod ProactiveVLM.Editor.Launch.Play</c>: the editor
    /// starts, opens the one scene and enters play mode, so the Space opens in VR with the flags the editor was
    /// started with, as it does when Play is pressed.
    /// </summary>
    public static class Launch
    {
        /// <summary>The one scene, which opens the Space when it starts.</summary>
        private const string ScenePath ="Assets/Scenes/" + SpaceLaunch.SceneName + ".unity";

        /// <summary>Opens the Space scene and enters play mode.</summary>
        public static void Play()
        {
            EditorSceneManager.OpenScene(ScenePath);
            EditorApplication.EnterPlaymode();
        }
    }
}
